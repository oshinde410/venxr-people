"""Leave and work-from-home requests."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, UTCDateTime, utcnow
from app.enums import HalfDaySession, RequestStatus
from app.models._common import TenantScoped, enum_col
from app.models.core import User


class LeaveType(TenantScoped, Base):
    __tablename__ = "leave_types"
    __table_args__ = (
        CheckConstraint("annual_quota >= 0", name="ck_leave_types_quota"),
        UniqueConstraint("tenant_id", "code", name="uq_leave_type_tenant_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10))  # e.g. CL, SL, EL
    name: Mapped[str] = mapped_column(String(60))
    annual_quota: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    allow_half_day: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class LeaveBalance(TenantScoped, Base):
    """Allocated and used days per person, leave type and calendar year.

    Pending days are computed from PENDING requests (not stored) to avoid drift.
    """

    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint("user_id", "leave_type_id", "year", name="uq_leave_balance"),
        CheckConstraint("used >= 0", name="ck_leave_balance_used"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id", ondelete="CASCADE"))
    year: Mapped[int] = mapped_column(Integer)
    allocated: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    used: Mapped[Decimal] = mapped_column(Numeric(5, 1), default=Decimal("0"))

    leave_type: Mapped[LeaveType] = relationship(lazy="joined")


class LeaveRequest(TenantScoped, Base):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_dates"),
        CheckConstraint("days > 0", name="ck_leave_days"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    leave_type_id: Mapped[int] = mapped_column(ForeignKey("leave_types.id"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    half_day: Mapped[bool] = mapped_column(Boolean, default=False)
    half_day_session: Mapped[HalfDaySession | None] = mapped_column(enum_col(HalfDaySession))
    days: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(enum_col(RequestStatus), default=RequestStatus.PENDING, index=True)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="joined")
    approver: Mapped[User | None] = relationship(foreign_keys=[approver_id], lazy="joined")
    leave_type: Mapped[LeaveType] = relationship(lazy="joined")


class WfhRequest(TenantScoped, Base):
    __tablename__ = "wfh_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[RequestStatus] = mapped_column(enum_col(RequestStatus), default=RequestStatus.PENDING, index=True)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decision_comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="joined")
    approver: Mapped[User | None] = relationship(foreign_keys=[approver_id], lazy="joined")
    dates: Mapped[list["WfhDate"]] = relationship(
        back_populates="request", cascade="all, delete-orphan", lazy="selectin", order_by="WfhDate.date"
    )


class WfhDate(TenantScoped, Base):
    """One requested WFH date. Lets a request cover non-consecutive days."""

    __tablename__ = "wfh_dates"
    __table_args__ = (UniqueConstraint("request_id", "date", name="uq_wfh_request_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("wfh_requests.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date, index=True)

    request: Mapped[WfhRequest] = relationship(back_populates="dates")
