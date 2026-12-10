"""Leave types, balances, requests, approvals and the team calendar (module M2)."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin, require_manager_or_admin
from app.enums import RequestStatus
from app.models import Holiday, LeaveBalance, LeaveRequest, LeaveType, User, WfhDate, WfhRequest
from app.schemas.attendance import DecisionIn
from app.schemas.common import UserBrief
from app.schemas.requests import (
    BalanceOut, BalanceSet, CalendarEntry, LeaveRequestIn, LeaveRequestOut, LeaveTypeIn, LeaveTypeOut,
)
from app.services import clock, hierarchy
from app.services import leave as leave_service
from app.services.approvals import restrict_to_approvable
from app.services.calendar import leave_days
from app.services.notify import audit, notify, notify_approvers

router = APIRouter(prefix="/api/leave", tags=["leave"])


def _leave_type_or_404(db: Session, type_id: int) -> LeaveType:
    leave_type = db.get(LeaveType, type_id)
    if leave_type is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave type not found")
    return leave_type


# ---------- Leave types (Admin) ----------

@router.get("/types", response_model=list[LeaveTypeOut])
def list_types(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(LeaveType).order_by(LeaveType.name)))


@router.post("/types", response_model=LeaveTypeOut, status_code=201)
def create_type(body: LeaveTypeIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(LeaveType).where(LeaveType.code == body.code.upper())):
        raise HTTPException(status.HTTP_409_CONFLICT, "A leave type with this code already exists")
    leave_type = LeaveType(**{**body.model_dump(), "code": body.code.upper()})
    db.add(leave_type)
    db.flush()
    audit(db, actor, "leave_type.created", "leave_type", leave_type.id, body.model_dump(mode="json"))
    db.commit()
    return leave_type


@router.put("/types/{type_id}", response_model=LeaveTypeOut)
def update_type(type_id: int, body: LeaveTypeIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    leave_type = _leave_type_or_404(db, type_id)
    for field, value in body.model_dump().items():
        setattr(leave_type, field, value.upper() if field == "code" else value)
    # Note: existing balances keep their allocation; HR can adjust individual balances.
    audit(db, actor, "leave_type.updated", "leave_type", type_id, body.model_dump(mode="json"))
    db.commit()
    return leave_type


# ---------- Balances ----------

def _balances(db: Session, user_id: int, year: int) -> list[BalanceOut]:
    result = []
    for leave_type in db.scalars(select(LeaveType).where(LeaveType.is_active.is_(True)).order_by(LeaveType.name)):
        summary = leave_service.balance_summary(db, user_id, leave_type, year)
        result.append(BalanceOut(leave_type=LeaveTypeOut.model_validate(leave_type), year=year, **summary))
    db.commit()
    return result


@router.get("/balances/me", response_model=list[BalanceOut])
def my_balances(year: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _balances(db, user.id, year or clock.today_local(db).year)


@router.get("/balances/{user_id}", response_model=list[BalanceOut])
def user_balances(user_id: int, year: int | None = None, actor: User = Depends(require_manager_or_admin),
                  db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None or not hierarchy.can_view_user(db, actor, target):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found in your team")
    return _balances(db, user_id, year or clock.today_local(db).year)


@router.put("/balances/{user_id}/{type_id}", response_model=list[BalanceOut])
def set_balance(user_id: int, type_id: int, body: BalanceSet, year: int | None = None,
                actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.get(User, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    leave_type = _leave_type_or_404(db, type_id)
    year = year or clock.today_local(db).year
    balance = leave_service.get_or_create_balance(db, user_id, leave_type, year)
    if body.allocated < balance.used:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Allocation cannot be below days already used ({balance.used})")
    old = balance.allocated
    balance.allocated = body.allocated
    audit(db, actor, "leave_balance.set", "leave_balance", balance.id,
          {"user_id": user_id, "type": leave_type.code, "year": year, "from": str(old), "to": str(body.allocated)})
    return _balances(db, user_id, year)


# ---------- Requests ----------

@router.get("/days")
def count_days(start: date, end: date, half_day: bool = False, _: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    """Preview how many leave days a date range will cost (skips weekends and holidays)."""
    if end < start:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "End date must be on or after the start date")
    return {"days": leave_days(db, start, end, half_day)}


@router.post("/requests", response_model=LeaveRequestOut, status_code=201)
def apply(body: LeaveRequestIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    leave_type = _leave_type_or_404(db, body.leave_type_id)
    request = leave_service.apply_leave(db, user, leave_type, body.start_date, body.end_date,
                                        body.half_day, body.half_day_session, body.reason)
    span = f"{body.start_date:%d %b}" if body.start_date == body.end_date else \
        f"{body.start_date:%d %b} – {body.end_date:%d %b}"
    notify_approvers(db, user, "New leave request",
                     f"{user.full_name} requested {request.days} day(s) of {leave_type.name} ({span}).", "/approvals")
    audit(db, user, "leave.requested", "leave_request", request.id)
    db.commit()
    return LeaveRequestOut.of(request)


@router.get("/requests/me", response_model=list[LeaveRequestOut])
def my_requests(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(LeaveRequest).where(LeaveRequest.user_id == user.id)
                      .order_by(LeaveRequest.start_date.desc()).limit(100))
    return [LeaveRequestOut.of(r) for r in rows]


@router.get("/pending", response_model=list[LeaveRequestOut])
def pending(actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    query = select(LeaveRequest).where(LeaveRequest.status == RequestStatus.PENDING).order_by(LeaveRequest.start_date)
    query, direct = restrict_to_approvable(db, actor, query, LeaveRequest.user_id)
    result = []
    for r in db.scalars(query):
        summary = leave_service.balance_summary(db, r.user_id, r.leave_type, r.start_date.year)
        # Show what is left *including* this request's own pending days.
        result.append(LeaveRequestOut.of(r, is_direct_report=r.user_id in direct,
                                         available_balance=summary["available"] + r.days))
    db.commit()
    return result


def _decide(db: Session, actor: User, request_id: int, approve: bool, comment: str | None) -> LeaveRequestOut:
    request = db.get(LeaveRequest, request_id, with_for_update={"of": LeaveRequest})
    if request is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    hierarchy.ensure_can_approve(db, actor, request.user)
    if request.status != RequestStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This request is already {request.status.lower()}")
    comment = (comment or "").strip() or None
    if not approve and not comment:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Please give a reason for rejecting")

    if approve:
        leave_service.approve(db, request)
    else:
        request.status = RequestStatus.REJECTED
    request.approver_id = actor.id
    request.decision_comment = comment
    request.decided_at = clock.now_utc()
    verb = "approved" if approve else "rejected"
    notify(db, request.user_id, f"Leave {verb}",
           f"{actor.full_name} {verb} your {request.leave_type.name} from {request.start_date:%d %b}."
           + (f" Comment: {comment}" if comment else ""), "/leave")
    audit(db, actor, f"leave.{verb}", "leave_request", request.id, {"comment": comment})
    db.commit()
    db.refresh(request)
    return LeaveRequestOut.of(request)


@router.post("/requests/{request_id}/approve", response_model=LeaveRequestOut)
def approve(request_id: int, body: DecisionIn, actor: User = Depends(require_manager_or_admin),
            db: Session = Depends(get_db)):
    return _decide(db, actor, request_id, True, body.comment)


@router.post("/requests/{request_id}/reject", response_model=LeaveRequestOut)
def reject(request_id: int, body: DecisionIn, actor: User = Depends(require_manager_or_admin),
           db: Session = Depends(get_db)):
    return _decide(db, actor, request_id, False, body.comment)


@router.post("/requests/{request_id}/cancel", response_model=LeaveRequestOut)
def cancel(request_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    request = db.get(LeaveRequest, request_id, with_for_update={"of": LeaveRequest})
    if request is None or (request.user_id != user.id and not user.is_admin):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Leave request not found")
    was_approved = request.status == RequestStatus.APPROVED
    leave_service.cancel(db, request, clock.today_local(db))
    if was_approved and request.approver_id and request.approver_id != user.id:
        notify(db, request.approver_id, "Approved leave cancelled",
               f"{request.user.full_name} cancelled leave from {request.start_date:%d %b}.", "/team")
    if request.user_id != user.id:
        notify(db, request.user_id, "Leave cancelled by HR",
               f"{user.full_name} cancelled your leave from {request.start_date:%d %b}.", "/leave")
    audit(db, user, "leave.cancelled", "leave_request", request.id)
    db.commit()
    return LeaveRequestOut.of(request)


# ---------- Team calendar ----------

@router.get("/calendar", response_model=list[CalendarEntry])
def team_calendar(month: str = Query(pattern=r"^\d{4}-\d{2}$"), actor: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """Leave (approved + pending), approved WFH and holidays for a month.

    Admins see everyone, managers their team (plus themselves), employees only themselves.
    """
    year, mon = map(int, month.split("-"))
    if not 1 <= mon <= 12:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid month")
    start = date(year, mon, 1)
    end = date(year + (mon == 12), mon % 12 + 1, 1)
    from datetime import timedelta
    end = end - timedelta(days=1)

    visible = hierarchy.visible_user_ids(db, actor)
    user_filter = None if visible is None else (visible | {actor.id})

    entries: list[CalendarEntry] = []
    leave_q = select(LeaveRequest).where(
        LeaveRequest.status.in_([RequestStatus.APPROVED, RequestStatus.PENDING]),
        LeaveRequest.start_date <= end, LeaveRequest.end_date >= start)
    if user_filter is not None:
        leave_q = leave_q.where(LeaveRequest.user_id.in_(user_filter))
    for r in db.scalars(leave_q):
        entries.append(CalendarEntry(kind="LEAVE", user=UserBrief.of(r.user), start_date=r.start_date,
                                     end_date=r.end_date, label=r.leave_type.name, status=r.status,
                                     half_day=r.half_day))
    wfh_q = select(WfhDate).join(WfhRequest, WfhRequest.id == WfhDate.request_id).where(
        WfhRequest.status == RequestStatus.APPROVED, WfhDate.date.between(start, end))
    if user_filter is not None:
        wfh_q = wfh_q.where(WfhDate.user_id.in_(user_filter))
    for d in db.scalars(wfh_q):
        entries.append(CalendarEntry(kind="WFH", user=UserBrief.of(d.request.user), start_date=d.date,
                                     end_date=d.date, label="Work from home", status="APPROVED"))
    for h in db.scalars(select(Holiday).where(Holiday.date.between(start, end))):
        entries.append(CalendarEntry(kind="HOLIDAY", user=None, start_date=h.date, end_date=h.date,
                                     label=h.name, status="APPROVED"))
    return sorted(entries, key=lambda e: (e.start_date, e.kind))
