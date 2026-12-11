import math
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.enums import AttendanceMode, CheckoutLocationStatus, ClosedBy, SessionStatus
from app.schemas.common import UserBrief
from app.schemas.network import WifiEvidenceIn


class PositionIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_m: float | None = Field(default=None, ge=0, le=100_000)

    @field_validator("latitude", "longitude", "accuracy_m")
    @classmethod
    def finite(cls, value):
        if value is not None and not math.isfinite(value):
            raise ValueError("must be a finite number")
        return value


class CheckInIn(BaseModel):
    position: PositionIn | None = None
    wifi: WifiEvidenceIn | None = None
    location_consent: bool = Field(description="User explicitly agreed to share location for this punch")


class CheckOutIn(BaseModel):
    position: PositionIn | None = None
    # Why there is no position, if there isn't one (permission denied / unavailable).
    location_status: CheckoutLocationStatus = CheckoutLocationStatus.UNAVAILABLE


class SessionOut(BaseModel):
    """An attendance session as shown to its owner. Raw coordinates are never returned."""

    id: int
    work_date: date
    mode: AttendanceMode
    status: SessionStatus
    office_name: str | None
    check_in_at: datetime
    check_out_at: datetime | None
    closed_by: ClosedBy | None
    distance_m: float | None
    checkout_location: CheckoutLocationStatus | None
    minutes: int
    verified_by: Literal["GPS", "WIFI"] | None = None

    @classmethod
    def of(cls, s, minutes: int) -> "SessionOut":
        return cls(id=s.id, work_date=s.work_date, mode=s.mode, status=s.status,
                   office_name=s.office.name if s.office else None, check_in_at=s.check_in_at,
                   check_out_at=s.check_out_at, closed_by=s.closed_by, distance_m=s.check_in_distance_m,
                   checkout_location=s.check_out_location_status, minutes=minutes,
                   verified_by=s.check_in_verified_by)


class PresencePeriodOut(BaseModel):
    start: datetime
    end: datetime
    minutes: int
    ongoing: bool


class PresenceSummaryOut(BaseModel):
    """Time outside the office during today's office sessions, measured while the app was open."""

    tracked: bool
    outside_minutes: int
    untracked_minutes: int          # app closed/hidden or location unavailable: not guessed
    currently_outside: bool
    last_sample_at: datetime | None
    last_result: Literal["INSIDE", "OUTSIDE", "UNKNOWN"] | None
    periods: list[PresencePeriodOut]

    @classmethod
    def of(cls, summary) -> "PresenceSummaryOut":
        return cls(
            tracked=summary.tracked, outside_minutes=summary.outside_minutes,
            untracked_minutes=summary.untracked_minutes, currently_outside=summary.currently_outside,
            last_sample_at=summary.last_sample_at, last_result=summary.last_result,
            periods=[PresencePeriodOut(start=p.start, end=p.end, minutes=p.minutes, ongoing=p.ongoing)
                     for p in summary.periods],
        )


class AttendanceLocationOut(BaseModel):
    session_id: int
    action: Literal["CHECK_IN", "CHECK_OUT"]
    latitude: float
    longitude: float


class TodayOut(BaseModel):
    date: date
    server_time: datetime
    status: str                     # NOT_CHECKED_IN | CHECKED_IN | CHECKED_OUT
    active_session: SessionOut | None
    completed_minutes: int          # minutes from sessions already closed today
    total_minutes: int              # completed + running session, as of server_time
    sessions: list[SessionOut]
    wfh_approved: bool
    leave: str | None               # e.g. "Casual Leave (first half)" if on approved leave
    missed_checkouts: list[SessionOut]  # earlier sessions awaiting regularisation
    location_consent_given: bool
    location_points: list[AttendanceLocationOut]
    location_check_interval_hours: int
    presence_check_interval_minutes: int = 5
    presence_tracking_enabled: bool = False   # the user agreed to the current monitoring consent
    presence: PresenceSummaryOut | None = None


class LocationMonitorOut(BaseModel):
    active: bool
    consent_required: bool = False
    server_time: datetime
    session_id: int | None = None
    mode: AttendanceMode | None = None
    check_in_at: datetime | None = None
    interval_hours: int
    last_check_at: datetime | None = None
    next_check_at: datetime | None = None
    presence_active: bool = False
    presence_consent_required: bool = False
    presence_interval_minutes: int = 5
    presence_next_at: datetime | None = None


class LocationCheckIn(BaseModel):
    position: PositionIn | None = None
    wifi: WifiEvidenceIn | None = None
    location_status: Literal["CAPTURED", "DENIED", "UNAVAILABLE"] = "CAPTURED"

    @model_validator(mode="after")
    def position_matches_status(self):
        if self.location_status == "CAPTURED" and self.position is None:
            raise ValueError("A position is required for a captured location check")
        if self.location_status != "CAPTURED" and self.position is not None:
            raise ValueError("A position cannot be included for an unavailable check")
        return self


class LocationCheckOut(BaseModel):
    checked_at: datetime
    next_check_at: datetime
    result: Literal["INSIDE", "OUTSIDE", "UNKNOWN"]
    consecutive_outside: int
    hr_notified: bool
    source: Literal["GPS", "WIFI", "NONE"] = "NONE"


class PresenceCheckOut(BaseModel):
    sampled_at: datetime
    next_at: datetime
    result: Literal["INSIDE", "OUTSIDE", "UNKNOWN"]
    source: Literal["GPS", "WIFI", "NONE"]
    presence: PresenceSummaryOut


class BackgroundMonitorTokenOut(BaseModel):
    access_token: str
    expires_at: datetime
    session_id: int


class BackgroundWifiSampleOut(BaseModel):
    sampled_at: datetime
    next_at: datetime
    result: Literal["INSIDE", "OUTSIDE", "UNKNOWN"]
    source: Literal["GPS", "WIFI", "NONE"]
    hr_notified: bool = False
    consecutive_outside: int = 0


class DaySummary(BaseModel):
    date: date
    minutes: int
    first_in: datetime | None
    last_out: datetime | None
    modes: list[AttendanceMode]
    has_missed_checkout: bool
    sessions: list[SessionOut]
    outside_minutes: int | None = None      # None when no office presence was tracked that day


class TeamRow(BaseModel):
    user: UserBrief
    status: str   # IN_OFFICE | WFH | CHECKED_OUT | NOT_CHECKED_IN | ON_LEAVE | WFH_NOT_CHECKED_IN | MISSED_CHECKOUT
    mode: AttendanceMode | None
    office_name: str | None
    first_in: datetime | None
    last_out: datetime | None
    minutes: int
    leave: str | None
    wfh_approved: bool
    outside_minutes: int | None = None
    currently_outside: bool = False


class TeamDayOut(BaseModel):
    date: date
    server_time: datetime
    counts: dict[str, int]
    rows: list[TeamRow]


class RegularisationIn(BaseModel):
    session_id: int | None = None       # fix a missed check-out of this session
    work_date: date | None = None       # or: add a whole missing day (no session at all)
    mode: AttendanceMode = AttendanceMode.OFFICE
    requested_check_in: datetime | None = None
    requested_check_out: datetime
    reason: str = Field(min_length=5, max_length=1000)

    @model_validator(mode="after")
    def check_target(self):
        if (self.session_id is None) == (self.work_date is None):
            raise ValueError("Provide either session_id or work_date")
        if self.session_id is None and self.requested_check_in is None:
            raise ValueError("requested_check_in is required when adding a missing day")
        for value in (self.requested_check_in, self.requested_check_out):
            if value is not None and value.tzinfo is None:
                raise ValueError("Times must include a timezone offset")
        return self


class ManualAttendanceIn(BaseModel):
    employee_id: int = Field(gt=0)
    work_date: date
    check_in_time: time
    check_out_time: time
    mode: AttendanceMode = AttendanceMode.OFFICE
    reason: str = Field(min_length=5, max_length=1000)

    @field_validator("check_in_time", "check_out_time")
    @classmethod
    def local_times_have_no_offset(cls, value: time) -> time:
        if value.tzinfo is not None:
            raise ValueError("Times must be local wall-clock times without a timezone offset")
        return value

    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Reason must contain at least five non-space characters")
        return value

    @model_validator(mode="after")
    def check_times(self):
        if self.check_out_time <= self.check_in_time:
            raise ValueError("Check-out time must be after check-in time on the same date")
        return self


class RegularisationOut(BaseModel):
    id: int
    user: UserBrief
    session_id: int | None
    work_date: date
    requested_check_in: datetime
    requested_check_out: datetime
    reason: str
    status: str
    approver: UserBrief | None
    decision_comment: str | None
    decided_at: datetime | None
    created_at: datetime
    is_direct_report: bool | None = None

    @classmethod
    def of(cls, r, is_direct: bool | None = None) -> "RegularisationOut":
        return cls(id=r.id, user=UserBrief.of(r.user), session_id=r.session_id, work_date=r.work_date,
                   requested_check_in=r.requested_check_in, requested_check_out=r.requested_check_out,
                   reason=r.reason, status=r.status, approver=UserBrief.of(r.approver),
                   decision_comment=r.decision_comment, decided_at=r.decided_at, created_at=r.created_at,
                   is_direct_report=is_direct)


class DecisionIn(BaseModel):
    comment: str | None = Field(default=None, max_length=1000)
