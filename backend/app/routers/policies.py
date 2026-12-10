"""Policy document centre (module M6): PDFs with version history and acknowledgements."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import PolicyAcknowledgement, PolicyDocument, PolicyVersion, StoredFile, User
from app.schemas.common import UserBrief
from app.services.files import PDF_TYPES, file_response, save_upload
from app.services.notify import audit, notify

router = APIRouter(prefix="/api/policies", tags=["policies"])


class VersionOut(BaseModel):
    id: int
    version_no: int
    effective_date: date
    change_note: str | None
    uploaded_by: str | None
    created_at: datetime
    file_size: int | None = None


class PolicyOut(BaseModel):
    id: int
    title: str
    category: str
    description: str | None
    current_version: VersionOut | None
    acknowledged: bool
    versions: list[VersionOut] | None = None


class PolicyMetaIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=2000)


def _version(v: PolicyVersion) -> VersionOut:
    return VersionOut(id=v.id, version_no=v.version_no, effective_date=v.effective_date, change_note=v.change_note,
                      uploaded_by=v.uploaded_by.full_name if v.uploaded_by else None, created_at=v.created_at)


def _acked_version_ids(db: Session, user: User) -> set[int]:
    return set(db.scalars(select(PolicyAcknowledgement.version_id).where(PolicyAcknowledgement.user_id == user.id)))


def _out(p: PolicyDocument, acked: set[int], with_versions: bool = False) -> PolicyOut:
    current = p.current_version
    return PolicyOut(id=p.id, title=p.title, category=p.category, description=p.description,
                     current_version=_version(current) if current else None,
                     acknowledged=bool(current and current.id in acked),
                     versions=[_version(v) for v in p.versions] if with_versions else None)


def _policy_or_404(db: Session, policy_id: int) -> PolicyDocument:
    policy = db.get(PolicyDocument, policy_id)
    if policy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Policy not found")
    return policy


def _notify_everyone(db: Session, actor: User, title: str, body: str, link: str) -> None:
    for uid in db.scalars(select(User.id).where(User.is_active.is_(True), User.id != actor.id)):
        notify(db, uid, title, body, link)


@router.get("", response_model=list[PolicyOut])
def list_policies(q: str | None = Query(default=None, max_length=100), category: str | None = None,
                  user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = select(PolicyDocument).order_by(PolicyDocument.category, PolicyDocument.title)
    if category:
        query = query.where(PolicyDocument.category == category)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(or_(func.lower(PolicyDocument.title).like(like),
                                func.lower(PolicyDocument.description).like(like),
                                func.lower(PolicyDocument.category).like(like)))
    acked = _acked_version_ids(db, user)
    return [_out(p, acked) for p in db.scalars(query)]


@router.get("/categories")
def policy_categories(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(PolicyDocument.category).distinct().order_by(PolicyDocument.category)))


@router.post("", response_model=PolicyOut, status_code=201)
async def create_policy(
    title: str = Form(..., min_length=2, max_length=200), category: str = Form(..., min_length=2, max_length=60),
    effective_date: date = Form(...), description: str | None = Form(default=None, max_length=2000),
    file: UploadFile = File(...), actor: User = Depends(require_admin), db: Session = Depends(get_db),
):
    stored = await save_upload(db, file, actor, PDF_TYPES, get_settings().max_policy_bytes)
    policy = PolicyDocument(title=title.strip(), category=category.strip(), description=(description or "").strip() or None)
    policy.versions.append(PolicyVersion(version_no=1, file_id=stored.id, effective_date=effective_date,
                                         change_note="Initial version", uploaded_by_id=actor.id))
    db.add(policy)
    db.flush()
    _notify_everyone(db, actor, "New policy published", f"{policy.title} is now available.", f"/policies/{policy.id}")
    audit(db, actor, "policy.published", "policy", policy.id, {"title": policy.title})
    db.commit()
    return _out(policy, set(), with_versions=True)


@router.get("/{policy_id}", response_model=PolicyOut)
def get_policy(policy_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _out(_policy_or_404(db, policy_id), _acked_version_ids(db, user), with_versions=True)


@router.put("/{policy_id}", response_model=PolicyOut)
def update_policy(policy_id: int, body: PolicyMetaIn, actor: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    policy = _policy_or_404(db, policy_id)
    policy.title, policy.category, policy.description = body.title, body.category, body.description
    audit(db, actor, "policy.updated", "policy", policy.id, body.model_dump())
    db.commit()
    return _out(policy, _acked_version_ids(db, actor), with_versions=True)


@router.post("/{policy_id}/versions", response_model=PolicyOut, status_code=201)
async def upload_version(policy_id: int, effective_date: date = Form(...),
                         change_note: str | None = Form(default=None, max_length=1000), file: UploadFile = File(...),
                         actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    policy = _policy_or_404(db, policy_id)
    stored = await save_upload(db, file, actor, PDF_TYPES, get_settings().max_policy_bytes)
    next_no = (db.scalar(select(func.max(PolicyVersion.version_no)).where(PolicyVersion.policy_id == policy.id)) or 0) + 1
    db.add(PolicyVersion(policy_id=policy.id, version_no=next_no, file_id=stored.id, effective_date=effective_date,
                         change_note=(change_note or "").strip() or None, uploaded_by_id=actor.id))
    db.flush()
    db.refresh(policy)
    _notify_everyone(db, actor, "Policy updated", f"{policy.title} has a new version (v{next_no}).",
                     f"/policies/{policy.id}")
    audit(db, actor, "policy.version_uploaded", "policy", policy.id, {"version": next_no})
    db.commit()
    return _out(policy, set(), with_versions=True)


@router.get("/versions/{version_id}/file")
def version_file(version_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    version = db.get(PolicyVersion, version_id)
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return file_response(db.get(StoredFile, version.file_id))


@router.post("/{policy_id}/acknowledge", response_model=PolicyOut)
def acknowledge(policy_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    policy = _policy_or_404(db, policy_id)
    current = policy.current_version
    if current is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This policy has no document yet")
    if not db.scalar(select(PolicyAcknowledgement).where(PolicyAcknowledgement.version_id == current.id,
                                                         PolicyAcknowledgement.user_id == user.id)):
        db.add(PolicyAcknowledgement(version_id=current.id, user_id=user.id))
        db.commit()
    return _out(policy, _acked_version_ids(db, user), with_versions=True)


@router.get("/{policy_id}/acknowledgements")
def acknowledgement_report(policy_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    policy = _policy_or_404(db, policy_id)
    current = policy.current_version
    if current is None:
        return {"version_no": None, "acknowledged": [], "pending": []}
    acks = {a.user_id: a.acknowledged_at for a in db.scalars(
        select(PolicyAcknowledgement).where(PolicyAcknowledgement.version_id == current.id))}
    people = list(db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)))
    return {
        "version_no": current.version_no,
        "acknowledged": [{"user": UserBrief.of(u).model_dump(), "at": acks[u.id].isoformat()} for u in people if u.id in acks],
        "pending": [UserBrief.of(u).model_dump() for u in people if u.id not in acks],
    }
