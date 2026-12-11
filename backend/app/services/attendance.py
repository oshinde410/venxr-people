"""Check-in / check-out business rules for GPS attendance (module M1)."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.enums import AttendanceMode, CheckoutLocationStatus, ClosedBy, SessionStatus
from app.models import AttendanceSession, Office, User
from app.services import clock
from app.services.calendar import approved_leave_on, has_approved_wfh
from app.services.geofence import OfficePoint, evaluate_geofence
from app.services.notify import audit
from app.services.settings import get_company_settings


class AttendanceError(HTTPException):
    """HTTP error carrying a stable machine-readable `code` the app can react to."""

    def __init__(self, status_code: int, code: str, message: str, extra: dict | None = None):
        super().__init__(status_code, detail={"code": code, "message": message, **(extra or {})})


@dataclass
class Position:
    latitude: float
    longitude: float
    accuracy_m: float | None


def session_minutes(session: AttendanceSession, now: datetime) -> int:
    """Whole minutes worked in one session, always derived from stored timestamps."""
    if session.status == SessionStatus.MISSED_CHECKOUT or session.check_in_at is None:
        return 0
    end = session.check_out_at or now
    return max(0, int((end - session.check_in_at).total_seconds() // 60))


def office_point(office: Office) -> OfficePoint:
    boundary = None
    if office.geofence_type == "POLYGON" and office.boundary:
        boundary = tuple((float(lat), float(lng)) for lat, lng in office.boundary)
    return OfficePoint(office.id, office.name, office.latitude, office.longitude, office.radius_m,
                       boundary, float(office.boundary_buffer_m or 0))


def active_offices(db: Session) -> list[OfficePoint]:
    return [office_point(o) for o in db.scalars(select(Office).where(Office.is_active.is_(True)))]


def get_active_session(db: Session, user_id: int) -> AttendanceSession | None:
    return db.scalar(select(AttendanceSession).where(
        AttendanceSession.user_id == user_id, AttendanceSession.status == SessionStatus.ACTIVE))


def close_stale_sessions(db: Session, user_id: int, today: date) -> list[AttendanceSession]:
    """An ACTIVE session from a previous day means the person forgot to check out.

    We never invent a check-out time. The session is marked MISSED_CHECKOUT (counts 0 minutes)
    and the employee can ask their manager to regularise it.
    """
    stale = list(db.scalars(select(AttendanceSession).where(
        AttendanceSession.user_id == user_id,
        AttendanceSession.status == SessionStatus.ACTIVE,
        AttendanceSession.work_date < today,
    )))
    for session in stale:
        session.status = SessionStatus.MISSED_CHECKOUT
        audit(db, None, "attendance.missed_checkout", "attendance_session", session.id,
              {"work_date": session.work_date.isoformat()})
    if stale:
        db.flush()
    return stale


def check_in(db: Session, user: User, position: Position | None,
             wifi_office: Office | None = None) -> AttendanceSession:
    """Office check-in needs GPS inside a geofence or a strong signal from authorized office Wi-Fi."""
    now = clock.now_utc()
    today = clock.today_local(db)
    close_stale_sessions(db, user.id, today)

    if get_active_session(db, user.id):
        raise AttendanceError(status.HTTP_409_CONFLICT, "ALREADY_CHECKED_IN", "You are already checked in.")

    leave = approved_leave_on(db, user.id, today)
    if leave and not leave.half_day:
        raise AttendanceError(
            status.HTTP_409_CONFLICT, "ON_LEAVE",
            "You are on approved leave today. Cancel the leave first if you are working.")

    settings = get_company_settings(db)
    mode, office_id, distance, stored_position, verified_by = None, None, None, None, None
    geofence = None
    if position is not None:
        geofence = evaluate_geofence(position.latitude, position.longitude, position.accuracy_m,
                                     active_offices(db), settings.max_gps_accuracy_m)
        if geofence.inside:
            mode, office_id, distance, stored_position, verified_by = (
                AttendanceMode.OFFICE, geofence.office.id, geofence.distance_m, position, "GPS")
    if mode is None and wifi_office is not None:
        mode, office_id, stored_position, verified_by = (
            AttendanceMode.OFFICE, wifi_office.id, position, "WIFI")

    if mode is None:
        if has_approved_wfh(db, user.id, today):
            # Approved WFH: check-in from anywhere. We deliberately do NOT store a home location.
            mode = AttendanceMode.WFH
        elif geofence is None:
            raise AttendanceError(
                status.HTTP_400_BAD_REQUEST, "LOCATION_REQUIRED",
                "Check in from inside an office geofence or connect to its authorized Wi-Fi network.")
        else:
            extra = {"distance_m": round(geofence.distance_m) if geofence.distance_m is not None else None,
                     "office": geofence.office.name if geofence.office else None}
            raise AttendanceError(status.HTTP_403_FORBIDDEN, geofence.reason, geofence.message, extra)

    session = AttendanceSession(
        user_id=user.id, work_date=today, mode=mode, status=SessionStatus.ACTIVE, office_id=office_id,
        check_in_at=now,
        check_in_lat=stored_position.latitude if stored_position else None,
        check_in_lng=stored_position.longitude if stored_position else None,
        check_in_accuracy_m=stored_position.accuracy_m if stored_position else None,
        check_in_distance_m=round(distance, 1) if distance is not None else None,
        check_in_verified_by=verified_by,
    )
    db.add(session)
    try:
        db.flush()
    except IntegrityError:
        # Two taps raced each other; the database's unique index let only one through.
        db.rollback()
        raise AttendanceError(status.HTTP_409_CONFLICT, "ALREADY_CHECKED_IN", "You are already checked in.")
    return session


def check_out(db: Session, user: User, position: Position | None,
              location_status: CheckoutLocationStatus) -> AttendanceSession:
    """Check-out is allowed from anywhere. Location is recorded only if the phone provided it."""
    now = clock.now_utc()
    today = clock.today_local(db)
    stale = close_stale_sessions(db, user.id, today)

    session = get_active_session(db, user.id)
    if session is None:
        if stale:
            day = stale[-1].work_date.strftime("%d %b")
            raise AttendanceError(
                status.HTTP_409_CONFLICT, "MISSED_CHECKOUT",
                f"Your check-in from {day} was never checked out, so it was closed as a missed punch. "
                "Raise a regularisation request with your actual check-out time.",
                {"session_id": stale[-1].id})
        raise AttendanceError(status.HTTP_409_CONFLICT, "NOT_CHECKED_IN", "You are not checked in.")

    session.check_out_at = max(now, session.check_in_at)
    session.status = SessionStatus.COMPLETED
    session.closed_by = ClosedBy.USER
    if position is not None and session.mode == AttendanceMode.OFFICE:
        session.check_out_lat = position.latitude
        session.check_out_lng = position.longitude
        session.check_out_accuracy_m = position.accuracy_m
        session.check_out_location_status = CheckoutLocationStatus.CAPTURED
    elif position is not None:
        session.check_out_location_status = CheckoutLocationStatus.CAPTURED  # WFH: not stored, by design
    else:
        session.check_out_location_status = location_status
    db.flush()
    return session


def day_summary(db: Session, user_id: int, day: date) -> dict:
    now = clock.now_utc()
    sessions = list(db.scalars(
        select(AttendanceSession)
        .where(AttendanceSession.user_id == user_id, AttendanceSession.work_date == day)
        .order_by(AttendanceSession.check_in_at)
    ))
    return {
        "sessions": sessions,
        "total_minutes": sum(session_minutes(s, now) for s in sessions),
        "completed_minutes": sum(session_minutes(s, now) for s in sessions if s.status == SessionStatus.COMPLETED),
        "active": next((s for s in sessions if s.status == SessionStatus.ACTIVE), None),
    }


MAX_REGULARISED_SESSION = timedelta(hours=16)
