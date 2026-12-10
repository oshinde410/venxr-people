"""Expense claims (module M5): Submitted -> Approved (manager) -> Paid (HR/Finance), or Rejected."""
import csv
import io
from datetime import date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_admin, require_manager_or_admin
from app.enums import ExpenseStatus
from app.models import ExpenseClaim, StoredFile, User
from app.schemas.common import UserBrief
from app.services import clock, hierarchy
from app.services.approvals import restrict_to_approvable
from app.services.files import IMAGE_TYPES, PDF_TYPES, file_response, save_upload
from app.services.notify import audit, notify, notify_approvers

router = APIRouter(prefix="/api/expenses", tags=["expenses"])

CATEGORIES = {
    "TRAVEL": "Travel", "CLIENT_MEETING": "Client meeting", "FOOD": "Food & meals",
    "SUPPLIES": "Office supplies", "INTERNET_PHONE": "Internet & phone", "OTHER": "Other",
}


class ExpenseOut(BaseModel):
    id: int
    user: UserBrief
    category: str
    category_label: str
    amount: Decimal
    expense_date: date
    description: str
    has_receipt: bool
    status: str
    approver: UserBrief | None
    approved_at: datetime | None
    paid_at: datetime | None
    rejection_reason: str | None
    created_at: datetime
    is_direct_report: bool | None = None

    @classmethod
    def of(cls, e: ExpenseClaim, **extra) -> "ExpenseOut":
        return cls(id=e.id, user=UserBrief.of(e.user), category=e.category,
                   category_label=CATEGORIES.get(e.category, e.category), amount=e.amount,
                   expense_date=e.expense_date, description=e.description, has_receipt=e.receipt_file_id is not None,
                   status=e.status, approver=UserBrief.of(e.approver), approved_at=e.approved_at, paid_at=e.paid_at,
                   rejection_reason=e.rejection_reason, created_at=e.created_at, **extra)


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


def _claim_or_404(db: Session, claim_id: int) -> ExpenseClaim:
    claim = db.get(ExpenseClaim, claim_id, with_for_update={"of": ExpenseClaim})
    if claim is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expense claim not found")
    return claim


@router.get("/categories")
def categories(_: User = Depends(get_current_user)):
    return [{"code": k, "label": v} for k, v in CATEGORIES.items()]


@router.post("", response_model=ExpenseOut, status_code=201)
async def submit(
    category: str = Form(...), amount: Decimal = Form(..., gt=0, le=1_000_000, decimal_places=2),
    expense_date: date = Form(...), description: str = Form(..., min_length=3, max_length=1000),
    receipt: UploadFile = File(...),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    if category not in CATEGORIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown category")
    if expense_date > clock.today_local(db):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Expense date cannot be in the future")
    stored = await save_upload(db, receipt, user, IMAGE_TYPES | PDF_TYPES, get_settings().max_receipt_bytes)
    claim = ExpenseClaim(user_id=user.id, category=category, amount=amount, expense_date=expense_date,
                         description=description.strip(), receipt_file_id=stored.id)
    db.add(claim)
    db.flush()
    notify_approvers(db, user, "New expense claim",
                     f"{user.full_name} claimed ₹{amount} for {CATEGORIES[category].lower()}.", "/approvals")
    audit(db, user, "expense.submitted", "expense_claim", claim.id, {"amount": str(amount)})
    db.commit()
    return ExpenseOut.of(claim)


@router.get("/me", response_model=list[ExpenseOut])
def my_claims(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ExpenseClaim).where(ExpenseClaim.user_id == user.id)
                      .order_by(ExpenseClaim.id.desc()).limit(100))
    return [ExpenseOut.of(e) for e in rows]


@router.get("/pending", response_model=list[ExpenseOut])
def pending(actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    query = select(ExpenseClaim).where(ExpenseClaim.status == ExpenseStatus.SUBMITTED).order_by(ExpenseClaim.created_at)
    query, direct = restrict_to_approvable(db, actor, query, ExpenseClaim.user_id)
    return [ExpenseOut.of(e, is_direct_report=e.user_id in direct) for e in db.scalars(query)]


def _filtered(db: Session, month: str | None, status_filter: ExpenseStatus | None):
    query = select(ExpenseClaim).order_by(ExpenseClaim.expense_date.desc(), ExpenseClaim.id.desc())
    if month:
        year, mon = map(int, month.split("-"))
        start = date(year, mon, 1)
        end = date(year + (mon == 12), mon % 12 + 1, 1)
        query = query.where(ExpenseClaim.expense_date >= start, ExpenseClaim.expense_date < end)
    if status_filter:
        query = query.where(ExpenseClaim.status == status_filter)
    return db.scalars(query)


@router.get("", response_model=list[ExpenseOut])
def all_claims(month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
               status_filter: ExpenseStatus | None = Query(default=None, alias="status"),
               _: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [ExpenseOut.of(e) for e in _filtered(db, month, status_filter)]


@router.get("/export")
def export(month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
           status_filter: ExpenseStatus | None = Query(default=None, alias="status"),
           _: User = Depends(require_admin), db: Session = Depends(get_db)):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "employee", "email", "department", "category", "amount", "expense_date",
                     "description", "status", "approved_by", "approved_at", "paid_at", "rejection_reason"])
    for e in _filtered(db, month, status_filter):
        writer.writerow([e.id, e.user.full_name, e.user.email, e.user.department.name if e.user.department else "",
                         CATEGORIES.get(e.category, e.category), e.amount, e.expense_date.isoformat(), e.description,
                         e.status, e.approver.full_name if e.approver else "",
                         e.approved_at.isoformat() if e.approved_at else "", e.paid_at.isoformat() if e.paid_at else "",
                         e.rejection_reason or ""])
    return Response(buffer.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="expenses_{month or "all"}.csv"'})


@router.get("/{claim_id}/receipt")
def receipt(claim_id: int, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    claim = db.get(ExpenseClaim, claim_id)
    # 404 rather than 403 so outsiders cannot probe which claims exist.
    if claim is None or not hierarchy.can_view_user(db, actor, claim.user) or claim.receipt_file_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Receipt not found")
    return file_response(db.get(StoredFile, claim.receipt_file_id))


@router.post("/{claim_id}/approve", response_model=ExpenseOut)
def approve(claim_id: int, actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    claim = _claim_or_404(db, claim_id)
    hierarchy.ensure_can_approve(db, actor, claim.user)
    if claim.status != ExpenseStatus.SUBMITTED:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This claim is already {claim.status.lower()}")
    claim.status, claim.approver_id, claim.approved_at = ExpenseStatus.APPROVED, actor.id, clock.now_utc()
    notify(db, claim.user_id, "Expense approved",
           f"{actor.full_name} approved your ₹{claim.amount} claim. HR will process payment.", "/expenses")
    audit(db, actor, "expense.approved", "expense_claim", claim.id)
    db.commit()
    return ExpenseOut.of(claim)


@router.post("/{claim_id}/reject", response_model=ExpenseOut)
def reject(claim_id: int, body: RejectIn, actor: User = Depends(require_manager_or_admin),
           db: Session = Depends(get_db)):
    claim = _claim_or_404(db, claim_id)
    hierarchy.ensure_can_approve(db, actor, claim.user)
    # Managers reject submitted claims; HR/Finance may also reject an approved-but-unpaid claim.
    allowed = {ExpenseStatus.SUBMITTED} | ({ExpenseStatus.APPROVED} if actor.is_admin else set())
    if claim.status not in allowed:
        raise HTTPException(status.HTTP_409_CONFLICT, f"This claim is already {claim.status.lower()}")
    claim.status, claim.rejection_reason = ExpenseStatus.REJECTED, body.reason.strip()
    claim.approver_id = claim.approver_id or actor.id
    notify(db, claim.user_id, "Expense rejected", f"₹{claim.amount} claim rejected: {claim.rejection_reason}",
           "/expenses")
    audit(db, actor, "expense.rejected", "expense_claim", claim.id, {"reason": claim.rejection_reason})
    db.commit()
    return ExpenseOut.of(claim)


@router.post("/{claim_id}/mark-paid", response_model=ExpenseOut)
def mark_paid(claim_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    claim = _claim_or_404(db, claim_id)
    if claim.user_id == actor.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot mark your own claim as paid")
    if claim.status != ExpenseStatus.APPROVED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only approved claims can be marked paid")
    claim.status, claim.paid_by_id, claim.paid_at = ExpenseStatus.PAID, actor.id, clock.now_utc()
    notify(db, claim.user_id, "Expense paid", f"Your ₹{claim.amount} claim has been paid.", "/expenses")
    audit(db, actor, "expense.paid", "expense_claim", claim.id)
    db.commit()
    return ExpenseOut.of(claim)
