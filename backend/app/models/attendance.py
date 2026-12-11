"""GPS attendance sessions and missed-punch regularisation."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, UTCDateTime, utcnow
from app.enums import AttendanceMode, CheckoutLocationStatus, ClosedBy, RequestStatus, SessionStatus
from app.models._common import TenantScoped, enum_col
from app.models.core import Office, User


class AttendanceSession(TenantScoped, Base):
    """One check-in -> check-out interval. A person may have several sessions per day.

    Coordinates are captured only at punch moments. Scheduled samples are stored separately
    as status-only LocationCheck records. Minutes are derived from timestamps.
    """

    __tablename__ = "attendance_sessions"
    __table_args__ = (
        # At most one ACTIVE session per person, enforced by the database itself.
        Index(
            "uq_attendance_one_active_per_user", "user_id", unique=True,
            postgresql_where=text("status = 'ACTIVE'"),
            sqlite_where=text("status = 'ACTIVE'"),
        ),
        Index("ix_attendance_user_date", "user_id", "work_date"),
        CheckConstraint("check_out_at IS NULL OR check_out_at >= check_in_at", name="ck_attendance_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    work_date: Mapped[date] = mapped_column(Date, index=True)  # in company timezone
    mode: Mapped[AttendanceMode] = mapped_column(enum_col(AttendanceMode))
    status: Mapped[SessionStatus] = mapped_column(enum_col(SessionStatus), default=SessionStatus.ACTIVE)
    office_id: Mapped[int | None] = mapped_column(ForeignKey("offices.id", ondelete="SET NULL"))

    check_in_at: Mapped[datetime] = mapped_column(UTCDateTime)
    check_in_lat: Mapped[float | None] = mapped_column(Float)
    check_in_lng: Mapped[float | None] = mapped_column(Float)
    check_in_accuracy_m: Mapped[float | None] = mapped_column(Float)
    check_in_distance_m: Mapped[float | None] = mapped_column(Float)  # distance to office centre / edge
    # How office presence was confirmed at check-in: GPS or authorized office Wi-Fi.
    check_in_verified_by: Mapped[str | None] = mapped_column(String(10))

    check_out_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    check_out_lat: Mapped[float | None] = mapped_column(Float)
    check_out_lng: Mapped[float | None] = mapped_column(Float)
    check_out_accuracy_m: Mapped[float | None] = mapped_column(Float)
    check_out_location_status: Mapped[CheckoutLocationStatus | None] = mapped_column(enum_col(CheckoutLocationStatus))
    closed_by: Mapped[ClosedBy | None] = mapped_column(enum_col(ClosedBy))
    last_location_check_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_presence_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(lazy="joined")
    office: Mapped[Office | None] = relationship(lazy="joined")


class LocationCheck(TenantScoped, Base):
    """Privacy-minimized result of an in-app periodic geofence sample."""

    __tablename__ = "location_checks"
    __table_args__ = (
        CheckConstraint("result IN ('INSIDE', 'OUTSIDE', 'UNKNOWN')", name="ck_location_checks_result"),
        Index("ix_location_checks_session_time", "session_id", "checked_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("attendance_sessions.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    result: Mapped[str] = mapped_column(String(12))
    consecutive_outside: Mapped[int] = mapped_column(Integer, default=0)


class PresenceSample(TenantScoped, Base):
    """One in-app presence sample during an office session, used to measure time outside.

    Like LocationCheck, it stores only the result and how it was decided, never coordinates.
    """

    __tablename__ = "presence_samples"
    __table_args__ = (
        CheckConstraint("result IN ('INSIDE', 'OUTSIDE', 'UNKNOWN')", name="ck_presence_samples_result"),
        CheckConstraint("source IN ('GPS', 'WIFI', 'NONE')", name="ck_presence_samples_source"),
        Index("ix_presence_samples_session_time", "session_id", "sampled_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("attendance_sessions.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    sampled_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    result: Mapped[str] = mapped_column(String(12))
    source: Mapped[str] = mapped_column(String(10))


class RegularisationRequest(TenantScoped, Base):
    """Employee asks their manager to fix a missed punch (e.g. forgot to check out)."""

    __tablename__ = "regularisation_requests"
    __table_args__ = (
        CheckConstraint("requested_check_out > requested_check_in", name="ck_regularisation_order"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("attendance_sessions.id", ondelete="SET NULL"))
    work_date: Mapped[date] = mapped_column(Date)
    requested_check_in: Mapped[datetime] = mapped_column(UTCDateTime)
    requested_check_out: Mapped[datetime] = mapped_column(UTCDateTime)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(enum_col(RequestStatus), default=RequestStatus.PENDING)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="joined")
    approver: Mapped[User | None] = relationship(foreign_keys=[approver_id], lazy="joined")
