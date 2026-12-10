"""Working-day calculations and "what is this person doing on date X" lookups."""
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import RequestStatus
from app.models import Holiday, LeaveRequest, WfhDate, WfhRequest
from app.services.settings import weekend_days


def daterange(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def holiday_dates(db: Session, start: date, end: date) -> set[date]:
    return set(db.scalars(select(Holiday.date).where(Holiday.date.between(start, end))))


def working_days(db: Session, start: date, end: date) -> list[date]:
    weekends = weekend_days(db)
    holidays = holiday_dates(db, start, end)
    return [d for d in daterange(start, end) if d.isoweekday() not in weekends and d not in holidays]


def leave_days(db: Session, start: date, end: date, half_day: bool) -> Decimal:
    count = len(working_days(db, start, end))
    if half_day:
        return Decimal("0.5") if count == 1 else Decimal("0")
    return Decimal(count)


def approved_wfh_dates(db: Session, user_id: int, start: date, end: date) -> set[date]:
    rows = db.scalars(
        select(WfhDate.date)
        .join(WfhRequest, WfhRequest.id == WfhDate.request_id)
        .where(WfhDate.user_id == user_id, WfhRequest.status == RequestStatus.APPROVED,
               WfhDate.date.between(start, end))
    )
    return set(rows)


def has_approved_wfh(db: Session, user_id: int, day: date) -> bool:
    return day in approved_wfh_dates(db, user_id, day, day)


def approved_leave_on(db: Session, user_id: int, day: date) -> LeaveRequest | None:
    return db.scalar(
        select(LeaveRequest).where(
            LeaveRequest.user_id == user_id, LeaveRequest.status == RequestStatus.APPROVED,
            LeaveRequest.start_date <= day, LeaveRequest.end_date >= day,
        ).order_by(LeaveRequest.half_day)  # full-day first
    )
