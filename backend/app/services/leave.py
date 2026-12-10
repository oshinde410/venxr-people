"""Leave balances and the leave request lifecycle (module M2).

Balance rule: `available = allocated - used - pending`. `used` changes only when a request
is approved (deducted) or an approved request is cancelled (restored). Pending days are
computed live from PENDING requests so they can never drift out of sync.
"""
from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import RequestStatus
from app.models import LeaveBalance, LeaveRequest, LeaveType, User, WfhDate, WfhRequest
from app.services.calendar import leave_days


def get_or_create_balance(db: Session, user_id: int, leave_type: LeaveType, year: int) -> LeaveBalance:
    balance = db.scalar(select(LeaveBalance).where(
        LeaveBalance.user_id == user_id, LeaveBalance.leave_type_id == leave_type.id, LeaveBalance.year == year))
    if balance is None:
        balance = LeaveBalance(user_id=user_id, leave_type_id=leave_type.id, year=year,
                               allocated=leave_type.annual_quota, used=Decimal("0"))
        db.add(balance)
        db.flush()
    return balance


def pending_days(db: Session, user_id: int, leave_type_id: int, year: int, exclude_id: int | None = None) -> Decimal:
    query = select(func.coalesce(func.sum(LeaveRequest.days), 0)).where(
        LeaveRequest.user_id == user_id, LeaveRequest.leave_type_id == leave_type_id,
        LeaveRequest.status == RequestStatus.PENDING,
        LeaveRequest.start_date >= date(year, 1, 1), LeaveRequest.start_date <= date(year, 12, 31))
    if exclude_id:
        query = query.where(LeaveRequest.id != exclude_id)
    return Decimal(str(db.scalar(query) or 0))


def balance_summary(db: Session, user_id: int, leave_type: LeaveType, year: int) -> dict:
    balance = get_or_create_balance(db, user_id, leave_type, year)
    pending = pending_days(db, user_id, leave_type.id, year)
    return {"allocated": balance.allocated, "used": balance.used, "pending": pending,
            "available": balance.allocated - balance.used - pending}


def find_overlap(db: Session, user_id: int, start: date, end: date, half_day: bool, session: str | None,
                 exclude_id: int | None = None) -> LeaveRequest | None:
    query = select(LeaveRequest).where(
        LeaveRequest.user_id == user_id,
        LeaveRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED]),
        LeaveRequest.start_date <= end, LeaveRequest.end_date >= start)
    if exclude_id:
        query = query.where(LeaveRequest.id != exclude_id)
    for existing in db.scalars(query):
        # Two half-days on the same date are fine if they are different halves.
        if half_day and existing.half_day and existing.half_day_session != session:
            continue
        return existing
    return None


def apply_leave(db: Session, user: User, leave_type: LeaveType, start: date, end: date,
                half_day: bool, half_day_session: str | None, reason: str) -> LeaveRequest:
    if not leave_type.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This leave type is no longer available")
    if half_day and not leave_type.allow_half_day:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{leave_type.name} cannot be taken as a half day")
    if start.year != end.year:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Leave cannot span two calendar years. Please split it into two requests.")
    days = leave_days(db, start, end, half_day)
    if days <= 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The selected dates are all weekends or holidays")

    clash = find_overlap(db, user.id, start, end, half_day, half_day_session)
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"You already have {clash.status.lower()} leave from {clash.start_date:%d %b} "
                            f"to {clash.end_date:%d %b}")
    if not half_day:
        wfh_clash = db.scalar(select(WfhDate.date).join(WfhRequest, WfhRequest.id == WfhDate.request_id).where(
            WfhDate.user_id == user.id, WfhDate.date.between(start, end),
            WfhRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED])))
        if wfh_clash:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"You have a WFH request on {wfh_clash:%d %b}. Cancel it before applying for leave.")

    summary = balance_summary(db, user.id, leave_type, start.year)
    if days > summary["available"]:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Not enough {leave_type.name} balance: {summary['available']} day(s) available, "
                            f"{days} requested")

    request = LeaveRequest(user_id=user.id, leave_type_id=leave_type.id, start_date=start, end_date=end,
                           half_day=half_day, half_day_session=half_day_session, days=days, reason=reason.strip())
    db.add(request)
    db.flush()
    return request


def approve(db: Session, request: LeaveRequest) -> None:
    balance = get_or_create_balance(db, request.user_id, request.leave_type, request.start_date.year)
    if balance.used + request.days > balance.allocated:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Approving this would exceed the employee's leave balance. Ask HR to adjust the balance.")
    balance.used = balance.used + request.days
    request.status = RequestStatus.APPROVED


def cancel(db: Session, request: LeaveRequest, today: date) -> None:
    if request.status == RequestStatus.PENDING:
        request.status = RequestStatus.CANCELLED
        return
    if request.status == RequestStatus.APPROVED:
        if request.start_date < today:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Leave that has already started cannot be cancelled here. Contact HR.")
        balance = get_or_create_balance(db, request.user_id, request.leave_type, request.start_date.year)
        balance.used = max(Decimal("0"), balance.used - request.days)
        request.status = RequestStatus.CANCELLED
        return
    raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {request.status.lower()}")
