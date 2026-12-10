from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.enums import HalfDaySession
from app.schemas.common import ORMModel, UserBrief


class LeaveTypeIn(BaseModel):
    code: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9_]+$")
    name: str = Field(min_length=2, max_length=60)
    annual_quota: Decimal = Field(ge=0, le=365, decimal_places=1)
    allow_half_day: bool = True
    is_active: bool = True


class LeaveTypeOut(ORMModel):
    id: int
    code: str
    name: str
    annual_quota: Decimal
    allow_half_day: bool
    is_active: bool


class BalanceOut(BaseModel):
    leave_type: LeaveTypeOut
    year: int
    allocated: Decimal
    used: Decimal
    pending: Decimal
    available: Decimal


class BalanceSet(BaseModel):
    allocated: Decimal = Field(ge=0, le=365, decimal_places=1)


class LeaveRequestIn(BaseModel):
    leave_type_id: int
    start_date: date
    end_date: date
    half_day: bool = False
    half_day_session: HalfDaySession | None = None
    reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def check(self):
        if self.end_date < self.start_date:
            raise ValueError("End date must be on or after the start date")
        if self.half_day:
            if self.start_date != self.end_date:
                raise ValueError("A half-day leave must be for a single date")
            if self.half_day_session is None:
                raise ValueError("Choose first half or second half")
        else:
            self.half_day_session = None
        if (self.end_date - self.start_date).days > 60:
            raise ValueError("A single request can cover at most 60 days")
        return self


class LeaveRequestOut(BaseModel):
    id: int
    user: UserBrief
    leave_type: LeaveTypeOut
    start_date: date
    end_date: date
    half_day: bool
    half_day_session: HalfDaySession | None
    days: Decimal
    reason: str
    status: str
    approver: UserBrief | None
    decision_comment: str | None
    decided_at: datetime | None
    created_at: datetime
    is_direct_report: bool | None = None
    available_balance: Decimal | None = None  # shown to approvers

    @classmethod
    def of(cls, r, **extra) -> "LeaveRequestOut":
        return cls(id=r.id, user=UserBrief.of(r.user), leave_type=LeaveTypeOut.model_validate(r.leave_type),
                   start_date=r.start_date, end_date=r.end_date, half_day=r.half_day,
                   half_day_session=r.half_day_session, days=r.days, reason=r.reason, status=r.status,
                   approver=UserBrief.of(r.approver), decision_comment=r.decision_comment,
                   decided_at=r.decided_at, created_at=r.created_at, **extra)


class WfhRequestIn(BaseModel):
    dates: list[date] = Field(min_length=1, max_length=31)
    reason: str = Field(min_length=3, max_length=1000)


class WfhRequestOut(BaseModel):
    id: int
    user: UserBrief
    dates: list[date]
    reason: str
    status: str
    approver: UserBrief | None
    decision_comment: str | None
    decided_at: datetime | None
    created_at: datetime
    is_direct_report: bool | None = None

    @classmethod
    def of(cls, r, **extra) -> "WfhRequestOut":
        return cls(id=r.id, user=UserBrief.of(r.user), dates=[d.date for d in r.dates], reason=r.reason,
                   status=r.status, approver=UserBrief.of(r.approver), decision_comment=r.decision_comment,
                   decided_at=r.decided_at, created_at=r.created_at, **extra)


class CalendarEntry(BaseModel):
    kind: str            # LEAVE | WFH | HOLIDAY
    user: UserBrief | None
    start_date: date
    end_date: date
    label: str
    status: str
    half_day: bool = False
