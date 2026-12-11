"""GPS and native Wi-Fi attendance endpoints (module M1)."""
import csv
import io
from datetime import date, datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin, require_manager_or_admin
from app.enums import AttendanceMode, ClosedBy, RequestStatus, Role, SessionStatus
from app.models import (
    AttendanceSession, LeaveRequest, LocationCheck, PresenceSample, RegularisationRequest,
    User, WfhDate, WfhRequest,
)
from app.schemas.attendance import (
    AttendanceLocationOut, CheckInIn, CheckOutIn, DaySummary, DecisionIn, RegularisationIn,
    BackgroundMonitorTokenOut, BackgroundWifiSampleOut, LocationCheckIn, LocationCheckOut,
    LocationMonitorOut, ManualAttendanceIn, PresenceCheckOut, PresenceSummaryOut, RegularisationOut,
    SessionOut, TeamDayOut, TeamRow, TodayOut,
)
from app.schemas.common import UserBrief
from app.services import clock, hierarchy
from app.services.approvals import restrict_to_approvable
from app.services.attendance import (
    MAX_REGULARISED_SESSION, AttendanceError, Position, active_offices, check_in, check_out,
    close_stale_sessions, day_summary, session_minutes,
)
from app.services.calendar import approved_leave_on, has_approved_wfh
from app.services.notify import audit, notify, notify_approvers
from app.security import create_presence_monitor_token, decode_access_token
from app.services.network import matching_office
from app.services.presence import (
    PresenceSummary, classify, has_presence_consent, summarize_each, summarize_sessions,
)
from app.services.settings import get_company_settings

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
MAX_RANGE_DAYS = 93
_background_bearer = HTTPBearer(auto_error=False)


def _leave_label(leave: LeaveRequest | None) -> str | None:
    if leave is None:
        return None
    if leave.half_day:
        half = "first half" if leave.half_day_session == "FIRST_HALF" else "second half"
        return f"{leave.leave_type.name} ({half})"
    return leave.leave_type.name


def _today_payload(db: Session, user: User) -> TodayOut:
    now = clock.now_utc()
    today = clock.today_local(db)
    close_stale_sessions(db, user.id, today)
    summary = day_summary(db, user.id, today)
    active = summary["active"]
    missed = db.scalars(select(AttendanceSession).where(
        AttendanceSession.user_id == user.id, AttendanceSession.status == SessionStatus.MISSED_CHECKOUT,
        AttendanceSession.work_date >= today - timedelta(days=30),
        ~AttendanceSession.id.in_(select(RegularisationRequest.session_id).where(
            RegularisationRequest.session_id.is_not(None),
            RegularisationRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED]))),
    ).order_by(AttendanceSession.work_date.desc()))
    if active:
        state = "CHECKED_IN"
    elif summary["sessions"]:
        state = "CHECKED_OUT"
    else:
        state = "NOT_CHECKED_IN"
    location_points: list[AttendanceLocationOut] = []
    for session in summary["sessions"]:
        if session.mode != AttendanceMode.OFFICE:
            continue
        if session.check_in_lat is not None and session.check_in_lng is not None:
            location_points.append(AttendanceLocationOut(
                session_id=session.id, action="CHECK_IN",
                latitude=session.check_in_lat, longitude=session.check_in_lng,
            ))
        if session.check_out_lat is not None and session.check_out_lng is not None:
            location_points.append(AttendanceLocationOut(
                session_id=session.id, action="CHECK_OUT",
                latitude=session.check_out_lat, longitude=session.check_out_lng,
            ))
    company_settings = get_company_settings(db)
    interval = company_settings.presence_check_interval_minutes
    presence = summarize_sessions(db, summary["sessions"], now, interval).get(user.id)
    db.commit()
    return TodayOut(
        date=today, server_time=now, status=state,
        active_session=SessionOut.of(active, session_minutes(active, now)) if active else None,
        completed_minutes=summary["completed_minutes"], total_minutes=summary["total_minutes"],
        sessions=[SessionOut.of(s, session_minutes(s, now)) for s in summary["sessions"]],
        wfh_approved=has_approved_wfh(db, user.id, today),
        leave=_leave_label(approved_leave_on(db, user.id, today)),
        missed_checkouts=[SessionOut.of(s, 0) for s in missed],
        location_consent_given=user.location_consent_at is not None,
        location_points=location_points,
        location_check_interval_hours=company_settings.location_check_interval_hours,
        presence_check_interval_minutes=interval,
        presence_tracking_enabled=has_presence_consent(user),
        presence=PresenceSummaryOut.of(presence) if presence else None,
    )


@router.post("/check-in", response_model=TodayOut)
def do_check_in(body: CheckInIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    if not body.location_consent:
        raise AttendanceError(status.HTTP_400_BAD_REQUEST, "CONSENT_REQUIRED",
                              "Please agree to share your location for check-in.")
    if user.location_consent_at is None:
        user.location_consent_at = clock.now_utc()
        audit(db, user, "attendance.location_consent", "user", user.id)
    position = Position(body.position.latitude, body.position.longitude, body.position.accuracy_m) \
        if body.position else None
    session = check_in(db, user, position, matching_office(db, body.wifi))
    audit(db, user, "attendance.check_in", "attendance_session", session.id,
          {"mode": session.mode, "office_id": session.office_id, "distance_m": session.check_in_distance_m,
           "verified_by": session.check_in_verified_by})
    db.commit()
    return _today_payload(db, user)


@router.post("/check-out", response_model=TodayOut)
def do_check_out(body: CheckOutIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    position = Position(body.position.latitude, body.position.longitude, body.position.accuracy_m) \
        if body.position else None
    try:
        session = check_out(db, user, position, body.location_status)
    except AttendanceError:
        db.commit()  # keep any stale-session closure even though check-out itself failed
        raise
    audit(db, user, "attendance.check_out", "attendance_session", session.id,
          {"location": session.check_out_location_status})
    db.commit()
    return _today_payload(db, user)


@router.get("/me/today", response_model=TodayOut)
def my_today(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _today_payload(db, user)


@router.post("/admin/manual-entries", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def add_manual_attendance(
    body: ManualAttendanceIn,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Create an audited completed session for an employee in the actor's organization."""
    employee = db.get(User, body.employee_id)
    if employee is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")

    tz = clock.company_tz(db)
    today = clock.today_local(db)
    if body.work_date > today:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Attendance cannot be added for a future date")

    local_check_in = datetime.combine(body.work_date, body.check_in_time).replace(tzinfo=tz)
    local_check_out = datetime.combine(body.work_date, body.check_out_time).replace(tzinfo=tz)
    check_in_at = local_check_in.astimezone(timezone.utc)
    check_out_at = local_check_out.astimezone(timezone.utc)
    if check_out_at > clock.now_utc():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Check-out time cannot be in the future")
    if check_out_at - check_in_at > MAX_REGULARISED_SESSION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A session cannot be longer than 16 hours")

    overlap = db.scalar(select(AttendanceSession.id).where(
        AttendanceSession.user_id == employee.id,
        AttendanceSession.work_date == body.work_date,
        AttendanceSession.check_in_at < check_out_at,
        or_(AttendanceSession.check_out_at.is_(None), AttendanceSession.check_out_at > check_in_at),
    ).limit(1))
    if overlap is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This time overlaps an existing attendance session for the employee",
        )

    session = AttendanceSession(
        user_id=employee.id,
        work_date=body.work_date,
        mode=body.mode,
        status=SessionStatus.COMPLETED,
        check_in_at=check_in_at,
        check_out_at=check_out_at,
        check_out_location_status=None,
        closed_by=ClosedBy.ADMIN,
    )
    db.add(session)
    db.flush()
    details = {
        "employee_id": employee.id,
        "employee_email": employee.email,
        "work_date": body.work_date.isoformat(),
        "check_in_at": check_in_at.isoformat(),
        "check_out_at": check_out_at.isoformat(),
        "mode": body.mode.value,
        "reason": body.reason.strip(),
    }
    audit(db, actor, "attendance.manual_entry_created", "attendance_session", session.id, details)
    notify(
        db, employee.id, "Attendance added by HR",
        f"{actor.full_name} added attendance for {body.work_date:%d %b}: "
        f"{body.check_in_time:%H:%M}–{body.check_out_time:%H:%M}.",
        "/attendance",
    )
    db.commit()
    return SessionOut.of(session, session_minutes(session, clock.now_utc()))


def _active_monitor_session(db: Session, user: User) -> AttendanceSession | None:
    today = clock.today_local(db)
    closed = close_stale_sessions(db, user.id, today)
    if closed:
        db.commit()
    session = db.scalar(
        select(AttendanceSession)
        .where(
            AttendanceSession.user_id == user.id,
            AttendanceSession.status == SessionStatus.ACTIVE,
        )
        .with_for_update()
    )
    if (
        session is None
        or session.mode != AttendanceMode.OFFICE
        or user.location_consent_at is None
        or not user.is_active
    ):
        return None
    return session


def _background_monitor_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(_background_bearer),
    db: Session = Depends(get_db),
) -> tuple[User, AttendanceSession]:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = decode_access_token(credentials.credentials)
        if payload.get("purpose") != "office_wifi_monitor":
            raise ValueError("Wrong token purpose")
        user_id, token_version, tenant_id, session_id = (
            int(payload["uid"]), int(payload["tv"]), int(payload["tid"]), int(payload["sid"]),
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Background monitor token expired")
    except (jwt.PyJWTError, KeyError, TypeError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid background monitor token")

    db.info["tenant_id"] = tenant_id
    user = db.get(User, user_id)
    if (user is None or not user.is_active or user.must_change_password
            or user.token_version != token_version or user.tenant_id != tenant_id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Background monitor is no longer authorized")
    session = _active_monitor_session(db, user)
    if session is None or session.id != session_id:
        raise HTTPException(status.HTTP_409_CONFLICT, "The attendance session is no longer active")
    if not has_presence_consent(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Office Wi-Fi monitoring consent is no longer active")
    return user, session


def _presence_next_at(session: AttendanceSession, interval_minutes: int) -> datetime:
    return (session.last_presence_at or session.check_in_at) + timedelta(minutes=interval_minutes)


def _monitor_schedule(db: Session, session: AttendanceSession | None, user: User) -> LocationMonitorOut:
    settings = get_company_settings(db)
    interval = settings.location_check_interval_hours
    presence_interval = settings.presence_check_interval_minutes
    now = clock.now_utc()
    if session is None:
        return LocationMonitorOut(active=False, interval_hours=interval, server_time=now,
                                  presence_interval_minutes=presence_interval)
    base = session.last_location_check_at or session.check_in_at
    presence_allowed = has_presence_consent(user)
    return LocationMonitorOut(
        active=True,
        server_time=now,
        session_id=session.id,
        mode=session.mode,
        check_in_at=session.check_in_at,
        interval_hours=interval,
        last_check_at=session.last_location_check_at,
        next_check_at=base + timedelta(hours=interval),
        presence_active=presence_allowed,
        presence_consent_required=not presence_allowed,
        presence_interval_minutes=presence_interval,
        presence_next_at=_presence_next_at(session, presence_interval) if presence_allowed else None,
    )


@router.get("/location-monitor/status", response_model=LocationMonitorOut)
def location_monitor_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return the active office session and the next consented location/Wi-Fi check time."""
    session = _active_monitor_session(db, user)
    if session is not None and user.location_monitoring_consent_at is None:
        return LocationMonitorOut(
            active=False,
            consent_required=True,
            server_time=clock.now_utc(),
            interval_hours=get_company_settings(db).location_check_interval_hours,
            presence_consent_required=True,
        )
    return _monitor_schedule(db, session, user)


@router.post("/location-monitor/background-token", response_model=BackgroundMonitorTokenOut)
def issue_background_monitor_token(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    session = _active_monitor_session(db, user)
    if session is None or not has_presence_consent(user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Background Wi-Fi monitoring requires an active office check-in and current monitoring consent.",
        )
    token, expires_at = create_presence_monitor_token(
        user.id, user.token_version, user.tenant_id, session.id,
    )
    return BackgroundMonitorTokenOut(access_token=token, expires_at=expires_at, session_id=session.id)


def _classify_sample(db: Session, body: LocationCheckIn, settings):
    position = body.position if body.location_status == "CAPTURED" else None
    return classify(position, active_offices(db), settings.max_gps_accuracy_m,
                    matching_office(db, body.wifi), wifi_observed=body.wifi is not None)


def _record_presence(db: Session, session: AttendanceSession, user: User, now: datetime,
                     result: str, source: str) -> None:
    db.add(PresenceSample(session_id=session.id, user_id=user.id, sampled_at=now, result=result, source=source))
    session.last_presence_at = now


def _record_scheduled_check(
    db: Session, session: AttendanceSession, user: User, now: datetime, result: str,
) -> tuple[int, bool]:
    previous = db.scalar(
        select(LocationCheck)
        .where(LocationCheck.session_id == session.id)
        .order_by(LocationCheck.id.desc())
        .limit(1)
    )
    consecutive_outside = (
        previous.consecutive_outside + 1 if result == "OUTSIDE" and previous else
        1 if result == "OUTSIDE" else 0
    )
    db.add(LocationCheck(
        session_id=session.id,
        user_id=user.id,
        checked_at=now,
        result=result,
        consecutive_outside=consecutive_outside,
    ))
    session.last_location_check_at = now

    hr_user_ids = list(db.scalars(
        select(User.id).where(User.role == Role.HR_ADMIN, User.is_active.is_(True))
    ))
    hr_notified = result == "OUTSIDE" and consecutive_outside == 3 and bool(hr_user_ids)
    if hr_notified:
        for hr_user_id in hr_user_ids:
            notify(
                db,
                hr_user_id,
                "Employee outside office",
                f"{user.full_name} was outside the office on three consecutive scheduled checks.",
                "/attendance",
            )
    return consecutive_outside, hr_notified


@router.post("/location-monitor/check", response_model=LocationCheckOut)
def record_location_check(
    body: LocationCheckIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = _active_monitor_session(db, user)
    if session is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Periodic location checks require an active office check-in and current location consent.",
        )
    if user.location_monitoring_consent_at is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Scheduled location checks require your separate consent.",
        )

    settings = get_company_settings(db)
    now = clock.now_utc()
    due_at = (session.last_location_check_at or session.check_in_at) + timedelta(
        hours=settings.location_check_interval_hours
    )
    if now < due_at:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "The next location check is not due yet.")

    classification = _classify_sample(db, body, settings)
    result = classification.result

    consecutive_outside, hr_notified = _record_scheduled_check(db, session, user, now, result)
    if has_presence_consent(user):
        _record_presence(db, session, user, now, result, classification.source)

    db.commit()
    return LocationCheckOut(
        checked_at=now,
        next_check_at=now + timedelta(hours=settings.location_check_interval_hours),
        result=result,
        consecutive_outside=consecutive_outside,
        hr_notified=hr_notified,
        source=classification.source,
    )


@router.post("/location-monitor/presence", response_model=PresenceCheckOut)
def record_presence_check(
    body: LocationCheckIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """A frequent PWA sample used to measure time outside the office (never stores coordinates)."""
    session = _active_monitor_session(db, user)
    if session is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Presence checks require an active office check-in and current location consent.",
        )
    if not has_presence_consent(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Office presence checks require your updated consent.")

    settings = get_company_settings(db)
    interval = settings.presence_check_interval_minutes
    now = clock.now_utc()
    # Allow a little early: browser timers drift, and the client syncs to the server clock.
    if now < _presence_next_at(session, interval) - timedelta(seconds=30):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "The next presence check is not due yet.")

    classification = _classify_sample(db, body, settings)
    _record_presence(db, session, user, now, classification.result, classification.source)
    db.flush()
    today_sessions = list(db.scalars(select(AttendanceSession).where(
        AttendanceSession.user_id == user.id, AttendanceSession.work_date == session.work_date,
    )))
    summary = summarize_sessions(db, today_sessions, now, interval).get(user.id) or PresenceSummary()
    db.commit()
    return PresenceCheckOut(
        sampled_at=now,
        next_at=now + timedelta(minutes=interval),
        result=classification.result,
        source=classification.source,
        presence=PresenceSummaryOut.of(summary),
    )


@router.post("/location-monitor/background-wifi-sample", response_model=BackgroundWifiSampleOut)
def record_background_wifi_sample(
    body: LocationCheckIn,
    context: tuple[User, AttendanceSession] = Depends(_background_monitor_context),
    db: Session = Depends(get_db),
):
    """Accept a scoped native sample; persist only its result, never SSID, BSSID, or RSSI."""
    user, session = context
    settings = get_company_settings(db)
    now = clock.now_utc()
    interval = settings.presence_check_interval_minutes
    if now < _presence_next_at(session, interval) - timedelta(seconds=30):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "The next presence check is not due yet.")

    classification = _classify_sample(db, body, settings)
    _record_presence(db, session, user, now, classification.result, classification.source)
    scheduled_due_at = (session.last_location_check_at or session.check_in_at) + timedelta(
        hours=settings.location_check_interval_hours
    )
    consecutive_outside = 0
    hr_notified = False
    if now >= scheduled_due_at:
        consecutive_outside, hr_notified = _record_scheduled_check(
            db, session, user, now, classification.result,
        )
    else:
        previous = db.scalar(
            select(LocationCheck.consecutive_outside)
            .where(LocationCheck.session_id == session.id)
            .order_by(LocationCheck.id.desc())
            .limit(1)
        )
        consecutive_outside = previous or 0

    db.commit()
    return BackgroundWifiSampleOut(
        sampled_at=now,
        next_at=now + timedelta(minutes=interval),
        result=classification.result,
        source=classification.source,
        hr_notified=hr_notified,
        consecutive_outside=consecutive_outside,
    )


def _validate_range(start: date | None, end: date | None, today: date, default_days: int = 30) -> tuple[date, date]:
    end = end or today
    start = start or end - timedelta(days=default_days - 1)
    if start > end:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Start date must be before end date")
    if (end - start).days >= MAX_RANGE_DAYS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Choose a range of at most {MAX_RANGE_DAYS} days")
    return start, end


def _history(db: Session, user_id: int, start: date, end: date) -> list[DaySummary]:
    now = clock.now_utc()
    interval = get_company_settings(db).presence_check_interval_minutes
    sessions = list(db.scalars(select(AttendanceSession).where(
        AttendanceSession.user_id == user_id, AttendanceSession.work_date.between(start, end)
    ).order_by(AttendanceSession.work_date.desc(), AttendanceSession.check_in_at)))
    per_session = summarize_each(db, sessions, now, interval)
    by_day: dict[date, list[AttendanceSession]] = {}
    for s in sessions:
        by_day.setdefault(s.work_date, []).append(s)
    result = []
    for day, items in by_day.items():
        tracked = [per_session[s.id] for s in items if s.id in per_session and per_session[s.id].tracked]
        outs = [s.check_out_at for s in items if s.check_out_at]
        result.append(DaySummary(
            date=day, minutes=sum(session_minutes(s, now) for s in items),
            first_in=min(s.check_in_at for s in items), last_out=max(outs) if outs else None,
            modes=sorted({s.mode for s in items}),
            has_missed_checkout=any(s.status == SessionStatus.MISSED_CHECKOUT for s in items),
            sessions=[SessionOut.of(s, session_minutes(s, now)) for s in items],
            outside_minutes=sum(p.outside_minutes for p in tracked) if tracked else None,
        ))
    return result


@router.get("/me/history", response_model=list[DaySummary])
def my_history(start: date | None = None, end: date | None = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    start, end = _validate_range(start, end, clock.today_local(db))
    return _history(db, user.id, start, end)


@router.get("/users/{user_id}/history", response_model=list[DaySummary])
def user_history(user_id: int, start: date | None = None, end: date | None = None,
                 actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None or not hierarchy.can_view_user(db, actor, target):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found in your team")
    start, end = _validate_range(start, end, clock.today_local(db))
    return _history(db, target.id, start, end)


def _team_users(db: Session, actor: User, department_id: int | None) -> list[User]:
    visible = hierarchy.visible_user_ids(db, actor)
    query = select(User).where(User.is_active.is_(True)).order_by(User.full_name)
    if visible is not None:
        if not visible:
            return []
        query = query.where(User.id.in_(visible))
    if department_id:
        query = query.where(User.department_id == department_id)
    return list(db.scalars(query))


@router.get("/team", response_model=TeamDayOut)
def team_day(day: date | None = Query(default=None, alias="date"), department_id: int | None = None,
             actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    """Who is in, WFH, on leave or absent on a given day. Never returns coordinates."""
    now = clock.now_utc()
    day = day or clock.today_local(db)
    users = _team_users(db, actor, department_id)
    ids = [u.id for u in users]

    sessions: dict[int, list[AttendanceSession]] = {}
    leaves: dict[int, LeaveRequest] = {}
    wfh_ids: set[int] = set()
    presence: dict[int, PresenceSummary] = {}
    if ids:
        for s in db.scalars(select(AttendanceSession).where(
                AttendanceSession.user_id.in_(ids), AttendanceSession.work_date == day)
                .order_by(AttendanceSession.check_in_at)):
            sessions.setdefault(s.user_id, []).append(s)
        for lr in db.scalars(select(LeaveRequest).where(
                LeaveRequest.user_id.in_(ids), LeaveRequest.status == RequestStatus.APPROVED,
                LeaveRequest.start_date <= day, LeaveRequest.end_date >= day)):
            if lr.user_id not in leaves or not lr.half_day:
                leaves[lr.user_id] = lr
        wfh_ids = set(db.scalars(select(WfhDate.user_id).join(WfhRequest, WfhRequest.id == WfhDate.request_id)
                                 .where(WfhDate.user_id.in_(ids), WfhDate.date == day,
                                        WfhRequest.status == RequestStatus.APPROVED)))
        presence = summarize_sessions(
            db, [s for items in sessions.values() for s in items], now,
            get_company_settings(db).presence_check_interval_minutes,
        )

    rows, counts = [], {}
    for u in users:
        items = sessions.get(u.id, [])
        leave = leaves.get(u.id)
        active = next((s for s in items if s.status == SessionStatus.ACTIVE), None)
        if active:
            state = "IN_OFFICE" if active.mode == AttendanceMode.OFFICE else "WFH"
        elif any(s.status == SessionStatus.COMPLETED for s in items):
            state = "CHECKED_OUT"
        elif items:
            state = "MISSED_CHECKOUT"
        elif leave and not leave.half_day:
            state = "ON_LEAVE"
        elif u.id in wfh_ids:
            state = "WFH_NOT_CHECKED_IN"
        else:
            state = "NOT_CHECKED_IN"
        counts[state] = counts.get(state, 0) + 1
        outs = [s.check_out_at for s in items if s.check_out_at]
        latest = items[-1] if items else None
        rows.append(TeamRow(
            user=UserBrief.of(u), status=state, mode=latest.mode if latest else None,
            office_name=latest.office.name if latest and latest.office else None,
            first_in=items[0].check_in_at if items else None, last_out=max(outs) if outs and not active else None,
            minutes=sum(session_minutes(s, now) for s in items),
            leave=_leave_label(leave), wfh_approved=u.id in wfh_ids,
            outside_minutes=presence[u.id].outside_minutes if u.id in presence and presence[u.id].tracked else None,
            currently_outside=bool(active and u.id in presence and presence[u.id].currently_outside),
        ))
    return TeamDayOut(date=day, server_time=now, counts=counts, rows=rows)


@router.get("/export")
def export_csv(start: date | None = None, end: date | None = None, department_id: int | None = None,
               actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    """One row per session for the actor's permitted team. Times in company timezone."""
    tz = clock.company_tz(db)
    now = clock.now_utc()
    start, end = _validate_range(start, end, clock.today_local(db))
    users = {u.id: u for u in _team_users(db, actor, department_id)}
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["date", "employee", "email", "department", "manager", "mode", "office",
                     "check_in", "check_out", "minutes", "hours_minutes", "status", "closed_by",
                     "verified_by", "outside_minutes"])
    interval = get_company_settings(db).presence_check_interval_minutes
    if users:
        rows = list(db.scalars(select(AttendanceSession).where(
            AttendanceSession.user_id.in_(list(users)), AttendanceSession.work_date.between(start, end))
            .order_by(AttendanceSession.work_date, AttendanceSession.user_id, AttendanceSession.check_in_at)))
        per_session = summarize_each(db, rows, now, interval)
        for s in rows:
            u = users[s.user_id]
            minutes = session_minutes(s, now)
            presence = per_session.get(s.id)
            writer.writerow([
                s.work_date.isoformat(), u.full_name, u.email, u.department.name if u.department else "",
                u.manager.full_name if u.manager else "", s.mode, s.office.name if s.office else "",
                s.check_in_at.astimezone(tz).strftime("%Y-%m-%d %H:%M"),
                s.check_out_at.astimezone(tz).strftime("%Y-%m-%d %H:%M") if s.check_out_at else "",
                minutes, f"{minutes // 60:02d}:{minutes % 60:02d}", s.status, s.closed_by or "",
                s.check_in_verified_by or "",
                presence.outside_minutes if presence and presence.tracked else "",
            ])
    filename = f"attendance_{start.isoformat()}_{end.isoformat()}.csv"
    return Response(buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


# ---------- Missed-punch regularisation ----------

@router.post("/regularisations", response_model=RegularisationOut, status_code=201)
def request_regularisation(body: RegularisationIn, user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    tz = clock.company_tz(db)
    now = clock.now_utc()
    today = clock.today_local(db)
    close_stale_sessions(db, user.id, today)

    if body.requested_check_out > now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Check-out time cannot be in the future")

    if body.session_id is not None:
        session = db.get(AttendanceSession, body.session_id)
        if session is None or session.user_id != user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Attendance session not found")
        if session.status != SessionStatus.MISSED_CHECKOUT:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only a missed check-out can be regularised")
        check_in_at, work_date = session.check_in_at, session.work_date
    else:
        check_in_at, work_date = body.requested_check_in, body.work_date
        if work_date > today:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot regularise a future date")
        if clock.local_date(check_in_at, tz) != work_date:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Check-in time must be on the selected date")
        if db.scalar(select(AttendanceSession.id).where(AttendanceSession.user_id == user.id,
                                                        AttendanceSession.work_date == work_date)):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "You already have attendance on this date; regularise that session instead")

    if body.requested_check_out <= check_in_at:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Check-out must be after check-in")
    if body.requested_check_out - check_in_at > MAX_REGULARISED_SESSION:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A session cannot be longer than 16 hours")
    if db.scalar(select(RegularisationRequest.id).where(
            RegularisationRequest.user_id == user.id, RegularisationRequest.work_date == work_date,
            RegularisationRequest.status == RequestStatus.PENDING)):
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have a pending request for this date")

    request = RegularisationRequest(
        user_id=user.id, session_id=body.session_id, work_date=work_date, requested_check_in=check_in_at,
        requested_check_out=body.requested_check_out, reason=body.reason.strip())
    db.add(request)
    db.flush()
    notify_approvers(db, user, "Attendance regularisation request",
                     f"{user.full_name} asked to fix attendance for {work_date:%d %b}.", "/approvals")
    audit(db, user, "attendance.regularisation_requested", "regularisation_request", request.id)
    db.commit()
    return RegularisationOut.of(request)


@router.get("/regularisations/me", response_model=list[RegularisationOut])
def my_regularisations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(RegularisationRequest).where(RegularisationRequest.user_id == user.id)
                      .order_by(RegularisationRequest.id.desc()).limit(50))
    return [RegularisationOut.of(r) for r in rows]


@router.get("/regularisations/pending", response_model=list[RegularisationOut])
def pending_regularisations(actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    query = select(RegularisationRequest).where(RegularisationRequest.status == RequestStatus.PENDING) \
        .order_by(RegularisationRequest.created_at)
    query, direct = restrict_to_approvable(db, actor, query, RegularisationRequest.user_id)
    return [RegularisationOut.of(r, r.user_id in direct) for r in db.scalars(query)]


def _decide_regularisation(db: Session, actor: User, request_id: int, approve: bool, comment: str | None):
    request = db.get(RegularisationRequest, request_id)
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    hierarchy.ensure_can_approve(db, actor, request.user)
    if request.status != RequestStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {request.status.lower()}")
    if not approve and not (comment or "").strip():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please give a reason for rejecting")

    if approve:
        if request.session_id:
            session = db.get(AttendanceSession, request.session_id)
            if session is None or session.status != SessionStatus.MISSED_CHECKOUT:
                raise HTTPException(status.HTTP_409_CONFLICT, "This session has changed; ask for a new request")
            session.check_out_at = request.requested_check_out
            session.status = SessionStatus.COMPLETED
            session.closed_by = ClosedBy.REGULARISATION
        else:
            session = AttendanceSession(
                user_id=request.user_id, work_date=request.work_date, mode=AttendanceMode.OFFICE,
                status=SessionStatus.COMPLETED, check_in_at=request.requested_check_in,
                check_out_at=request.requested_check_out, closed_by=ClosedBy.REGULARISATION)
            db.add(session)
            db.flush()
            request.session_id = session.id

    request.status = RequestStatus.APPROVED if approve else RequestStatus.REJECTED
    request.approver_id = actor.id
    request.decision_comment = (comment or "").strip() or None
    request.decided_at = clock.now_utc()
    verb = "approved" if approve else "rejected"
    notify(db, request.user_id, f"Attendance fix {verb}",
           f"{actor.full_name} {verb} your request for {request.work_date:%d %b}."
           + (f" Comment: {request.decision_comment}" if request.decision_comment else ""), "/attendance")
    audit(db, actor, f"attendance.regularisation_{verb}", "regularisation_request", request.id)
    db.commit()
    return RegularisationOut.of(request)


@router.post("/regularisations/{request_id}/approve", response_model=RegularisationOut)
def approve_regularisation(request_id: int, body: DecisionIn, actor: User = Depends(require_manager_or_admin),
                           db: Session = Depends(get_db)):
    return _decide_regularisation(db, actor, request_id, True, body.comment)


@router.post("/regularisations/{request_id}/reject", response_model=RegularisationOut)
def reject_regularisation(request_id: int, body: DecisionIn, actor: User = Depends(require_manager_or_admin),
                          db: Session = Depends(get_db)):
    return _decide_regularisation(db, actor, request_id, False, body.comment)
