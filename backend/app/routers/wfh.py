"""Work-from-home requests and approvals (module M3).

An approved WFH date lets the employee check in from anywhere on that date (see services/attendance).
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_manager_or_admin
from app.enums import RequestStatus
from app.models import LeaveRequest, User, WfhDate, WfhRequest
from app.schemas.attendance import DecisionIn
from app.schemas.requests import WfhRequestIn, WfhRequestOut
from app.services import clock, hierarchy
from app.services.approvals import restrict_to_approvable
from app.services.calendar import working_days
from app.services.notify import audit, notify, notify_approvers

router = APIRouter(prefix="/api/wfh", tags=["wfh"])


def _fmt_dates(dates) -> str:
    dates = sorted(dates)
    if len(dates) <= 3:
        return ", ".join(f"{d:%d %b}" for d in dates)
    return f"{len(dates)} days from {dates[0]:%d %b}"


@router.post("/requests", response_model=WfhRequestOut, status_code=201)
def request_wfh(body: WfhRequestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = clock.today_local(db)
    dates = sorted(set(body.dates))
    if dates[0] < today:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "WFH cannot be requested for past dates")
    if (dates[-1] - today).days > 90:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "WFH can be requested at most 90 days ahead")
    workdays = set(working_days(db, dates[0], dates[-1]))
    off_days = [d for d in dates if d not in workdays]
    if off_days:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"{_fmt_dates(off_days)} {'is a' if len(off_days) == 1 else 'are'} weekend/holiday")

    clash = db.scalar(select(WfhDate.date).join(WfhRequest, WfhRequest.id == WfhDate.request_id).where(
        WfhDate.user_id == user.id, WfhDate.date.in_(dates),
        WfhRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED])))
    if clash:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You already have a WFH request for {clash:%d %b}")
    for d in dates:
        leave = db.scalar(select(LeaveRequest).where(
            LeaveRequest.user_id == user.id, LeaveRequest.half_day.is_(False),
            LeaveRequest.status.in_([RequestStatus.PENDING, RequestStatus.APPROVED]),
            LeaveRequest.start_date <= d, LeaveRequest.end_date >= d))
        if leave:
            raise HTTPException(status.HTTP_409_CONFLICT, f"You have leave on {d:%d %b}")

    request = WfhRequest(user_id=user.id, reason=body.reason.strip())
    request.dates = [WfhDate(user_id=user.id, date=d) for d in dates]
    db.add(request)
    db.flush()
    notify_approvers(db, user, "New WFH request", f"{user.full_name} requested WFH on {_fmt_dates(dates)}.",
                     "/approvals")
    audit(db, user, "wfh.requested", "wfh_request", request.id, {"dates": [d.isoformat() for d in dates]})
    db.commit()
    return WfhRequestOut.of(request)


@router.get("/requests/me", response_model=list[WfhRequestOut])
def my_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WfhRequest).where(WfhRequest.user_id == user.id)
                      .order_by(WfhRequest.id.desc()).limit(100))
    return [WfhRequestOut.of(r) for r in rows]


@router.get("/pending", response_model=list[WfhRequestOut])
def pending(actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    query = select(WfhRequest).where(WfhRequest.status == RequestStatus.PENDING).order_by(WfhRequest.created_at)
    query, direct = restrict_to_approvable(db, actor, query, WfhRequest.user_id)
    return [WfhRequestOut.of(r, is_direct_report=r.user_id in direct) for r in db.scalars(query)]


def _decide(db: Session, actor: User, request_id: int, approve: bool, comment: str | None) -> WfhRequestOut:
    request = db.get(WfhRequest, request_id, with_for_update={"of": WfhRequest})
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "WFH request not found")
    hierarchy.ensure_can_approve(db, actor, request.user)
    if request.status != RequestStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {request.status.lower()}")
    comment = (comment or "").strip() or None
    if not approve and not comment:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please give a reason for rejecting")
    request.status = RequestStatus.APPROVED if approve else RequestStatus.REJECTED
    request.approver_id = actor.id
    request.decision_comment = comment
    request.decided_at = clock.now_utc()
    verb = "approved" if approve else "rejected"
    dates = [d.date for d in request.dates]
    notify(db, request.user_id, f"WFH {verb}",
           f"{actor.full_name} {verb} your WFH for {_fmt_dates(dates)}." + (f" Comment: {comment}" if comment else ""),
           "/wfh")
    audit(db, actor, f"wfh.{verb}", "wfh_request", request.id, {"comment": comment})
    db.commit()
    return WfhRequestOut.of(request)


@router.post("/requests/{request_id}/approve", response_model=WfhRequestOut)
def approve(request_id: int, body: DecisionIn, actor: User = Depends(require_manager_or_admin),
            db: Session = Depends(get_db)):
    return _decide(db, actor, request_id, True, body.comment)


@router.post("/requests/{request_id}/reject", response_model=WfhRequestOut)
def reject(request_id: int, body: DecisionIn, actor: User = Depends(require_manager_or_admin),
           db: Session = Depends(get_db)):
    return _decide(db, actor, request_id, False, body.comment)


@router.post("/requests/{request_id}/cancel", response_model=WfhRequestOut)
def cancel(request_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    request = db.get(WfhRequest, request_id, with_for_update={"of": WfhRequest})
    if request is None or request.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "WFH request not found")
    if request.status not in (RequestStatus.PENDING, RequestStatus.APPROVED):
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {request.status.lower()}")
    today = clock.today_local(db)
    if request.status == RequestStatus.APPROVED and any(d.date < today for d in request.dates):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This WFH has already started and cannot be cancelled")
    request.status = RequestStatus.CANCELLED
    audit(db, user, "wfh.cancelled", "wfh_request", request.id)
    db.commit()
    return WfhRequestOut.of(request)
