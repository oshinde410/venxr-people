"""Employee directory, profiles and HR administration of people (module M0)."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_admin
from app.enums import BadgeAwardStatus, Role
from app.models import BadgeAward, Department, StoredFile, User
from app.schemas.common import Message, UserBrief, UserOut
from app.schemas.employees import (
    EmployeeCreate, EmployeeCreated, EmployeeUpdate, ImportResult, SelfProfileUpdate,
)
from app.security import generate_temp_password, hash_password
from app.services import hierarchy
from app.services.employees import (
    CSV_COLUMNS, check_role_change_allowed, create_employee, import_csv,
)
from app.services.email import EmailDeliveryError, send_employee_credentials
from app.services.files import IMAGE_TYPES, file_response, save_upload
from app.services.notify import audit

router = APIRouter(prefix="/api/employees", tags=["employees"])


class DirectoryEntry(UserBrief):
    email: str
    role: Role
    manager_id: int | None
    is_active: bool


class ProfileOut(BaseModel):
    """Profile page payload. `details` is only filled for self, managers in the chain and HR."""

    person: DirectoryEntry
    manager: UserBrief | None
    direct_reports: list[UserBrief]
    details: UserOut | None
    badges: list[dict]


def _entry(user: User) -> DirectoryEntry:
    brief = UserBrief.of(user)
    return DirectoryEntry(**brief.model_dump(), email=user.email, role=user.role,
                          manager_id=user.manager_id, is_active=user.is_active)


def _get_user_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    return user


@router.get("", response_model=list[DirectoryEntry])
def list_employees(
    q: str | None = Query(default=None, max_length=100),
    department_id: int | None = None,
    include_inactive: bool = False,
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    """Company directory — visible to everyone (names, titles, departments, work emails)."""
    query = select(User).order_by(User.full_name)
    if not (include_inactive and user.is_admin):
        query = query.where(User.is_active.is_(True))
    if department_id:
        query = query.where(User.department_id == department_id)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(or_(func.lower(User.full_name).like(like), func.lower(User.email).like(like),
                                func.lower(User.designation).like(like)))
    return [_entry(u) for u in db.scalars(query)]


@router.get("/import/template")
def import_template(_: User = Depends(require_admin)):
    sample = ",".join(CSV_COLUMNS) + "\n" + \
        "jane.doe@example.com,Jane Doe,Engineering Lead,Engineering,,MANAGER,2024-04-01,1990-06-15,\n"
    return Response(sample, media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="employees_template.csv"'})


@router.post("/import", response_model=ImportResult)
async def import_employees(file: UploadFile = File(...), actor: User = Depends(require_admin),
                           db: Session = Depends(get_db)):
    content = await file.read(2 * 1024 * 1024 + 1)
    if len(content) > 2 * 1024 * 1024:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "CSV must be under 2 MB")
    return import_csv(db, actor, content)


@router.put("/me", response_model=UserOut)
def update_my_profile(body: SelfProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if "phone" in body.model_fields_set:
        user.phone = body.phone
    if "birth_date" in body.model_fields_set:
        user.birth_date = body.birth_date
    db.commit()
    return UserOut.of(user)


@router.post("/me/photo", response_model=UserOut)
async def upload_my_photo(file: UploadFile = File(...), user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    stored = await save_upload(db, file, user, IMAGE_TYPES - {"image/heic", "image/heif"}, get_settings().max_photo_bytes)
    user.photo_file_id = stored.id
    db.commit()
    return UserOut.of(user)


@router.get("/{user_id}", response_model=ProfileOut)
def get_profile(user_id: int, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    person = _get_user_or_404(db, user_id)
    if not person.is_active and not actor.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    reports = db.scalars(select(User).where(User.manager_id == person.id, User.is_active.is_(True))
                         .order_by(User.full_name))
    awards = db.scalars(select(BadgeAward).where(
        BadgeAward.recipient_id == person.id, BadgeAward.status == BadgeAwardStatus.AWARDED)
        .order_by(BadgeAward.created_at.desc()))
    details = UserOut.of(person) if hierarchy.can_view_user(db, actor, person) else None
    if details is not None and actor.id != person.id and not actor.is_admin:
        details.birth_date = None
        details.location_monitoring_consent_at = None
    return ProfileOut(
        person=_entry(person), manager=UserBrief.of(person.manager),
        direct_reports=[UserBrief.of(r) for r in reports],
        details=details,
        badges=[{"id": a.id, "badge_name": a.badge.name, "icon": a.badge.icon, "citation": a.citation,
                 "given_by": a.given_by.full_name if a.given_by else None, "created_at": a.created_at.isoformat()}
                for a in awards],
    )


@router.get("/{user_id}/photo")
def get_photo(user_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    person = _get_user_or_404(db, user_id)
    if person.photo_file_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No photo")
    return file_response(db.get(StoredFile, person.photo_file_id))


@router.post("", response_model=EmployeeCreated, status_code=201)
def create(body: EmployeeCreate, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    check_role_change_allowed(actor, body.role)
    if body.department_id and db.get(Department, body.department_id) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Department not found")
    user, temp_password = create_employee(
        db, actor, email=body.email, full_name=body.full_name, role=body.role, designation=body.designation,
        department_id=body.department_id, joining_date=body.joining_date, birth_date=body.birth_date,
        phone=body.phone)
    if body.manager_id:
        hierarchy.set_manager(db, user, _get_user_or_404(db, body.manager_id))
    db.commit()
    email_sent: bool | None = None
    email_error: str | None = None
    try:
        send_employee_credentials(db, user, temp_password)
        email_sent = True
    except EmailDeliveryError as exc:
        email_sent = False
        email_error = str(exc)
    return EmployeeCreated(
        id=user.id, email=user.email, temporary_password=temp_password,
        email_sent=email_sent, email_error=email_error,
    )


@router.put("/{user_id}", response_model=UserOut)
def update(user_id: int, body: EmployeeUpdate, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _get_user_or_404(db, user_id)
    changes = body.model_dump(exclude_unset=True)

    if "role" in changes and changes["role"] != user.role:
        check_role_change_allowed(actor, changes["role"], user)
        if user.id == actor.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role")
    if user.role in (Role.SUPER_ADMIN, Role.HR_ADMIN) and actor.role != Role.SUPER_ADMIN and user.id != actor.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a Super-admin can edit another admin")
    if changes.get("department_id") and db.get(Department, changes["department_id"]) is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Department not found")
    if changes.get("is_active") is False:
        if user.id == actor.id:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot deactivate yourself")
        if hierarchy.direct_report_ids(db, user.id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Reassign this person's direct reports to another manager before deactivating them")
        user.token_version += 1  # sign them out everywhere

    if "manager_id" in changes:
        manager = _get_user_or_404(db, changes.pop("manager_id")) if body.manager_id else None
        hierarchy.set_manager(db, user, manager)
    for field, value in changes.items():
        setattr(user, field, value)

    audit(db, actor, "employee.updated", "user", user.id,
          {k: str(v) for k, v in body.model_dump(exclude_unset=True).items()})
    db.commit()
    db.refresh(user)
    return UserOut.of(user)


@router.post("/{user_id}/reset-password", response_model=EmployeeCreated)
def reset_password(user_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _get_user_or_404(db, user_id)
    if user.role in (Role.SUPER_ADMIN, Role.HR_ADMIN) and actor.role != Role.SUPER_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a Super-admin can reset an admin's password")
    temp = generate_temp_password()
    user.password_hash = hash_password(temp)
    user.must_change_password = True
    user.token_version += 1
    audit(db, actor, "employee.password_reset", "user", user.id)
    db.commit()
    email_sent: bool | None = None
    email_error: str | None = None
    try:
        send_employee_credentials(db, user, temp)
        email_sent = True
    except EmailDeliveryError as exc:
        email_sent = False
        email_error = str(exc)
    return EmployeeCreated(
        id=user.id, email=user.email, temporary_password=temp,
        email_sent=email_sent, email_error=email_error,
    )


@router.post("/{user_id}/photo", response_model=Message)
async def upload_photo(user_id: int, file: UploadFile = File(...), actor: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    user = _get_user_or_404(db, user_id)
    stored = await save_upload(db, file, actor, IMAGE_TYPES - {"image/heic", "image/heif"}, get_settings().max_photo_bytes)
    user.photo_file_id = stored.id
    db.commit()
    return Message(message="Photo updated")
