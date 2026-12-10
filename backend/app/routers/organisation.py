"""Departments and the organisation chart (module M7)."""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.models import Department, User
from app.schemas.common import Message, UserBrief
from app.schemas.employees import DepartmentIn, DepartmentOut
from app.services import hierarchy
from app.services.notify import audit

router = APIRouter(prefix="/api", tags=["organisation"])


class OrgNode(UserBrief):
    manager_id: int | None
    direct_count: int


class ReportingLineIn(BaseModel):
    user_id: int
    manager_id: int | None


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    counts = dict(db.execute(select(User.department_id, func.count()).where(User.is_active.is_(True))
                             .group_by(User.department_id)).all())
    return [DepartmentOut(id=d.id, name=d.name, headcount=counts.get(d.id, 0))
            for d in db.scalars(select(Department).order_by(Department.name))]


@router.post("/departments", response_model=DepartmentOut, status_code=201)
def create_department(body: DepartmentIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(Department).where(func.lower(Department.name) == body.name.strip().lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "A department with this name already exists")
    dept = Department(name=body.name.strip())
    db.add(dept)
    db.flush()
    audit(db, actor, "department.created", "department", dept.id, {"name": dept.name})
    db.commit()
    return DepartmentOut(id=dept.id, name=dept.name)


@router.put("/departments/{dept_id}", response_model=DepartmentOut)
def rename_department(dept_id: int, body: DepartmentIn, actor: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    dept.name = body.name.strip()
    audit(db, actor, "department.renamed", "department", dept.id, {"name": dept.name})
    db.commit()
    return DepartmentOut(id=dept.id, name=dept.name)


@router.delete("/departments/{dept_id}", response_model=Message)
def delete_department(dept_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    dept = db.get(Department, dept_id)
    if dept is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Department not found")
    if db.scalar(select(func.count()).select_from(User).where(User.department_id == dept_id)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Move everyone out of this department before deleting it")
    db.delete(dept)
    audit(db, actor, "department.deleted", "department", dept_id)
    db.commit()
    return Message(message="Department deleted")


@router.get("/org/chart", response_model=list[OrgNode])
def org_chart(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Flat list of active people with their manager; the app assembles the tree."""
    users = list(db.scalars(select(User).where(User.is_active.is_(True)).order_by(User.full_name)))
    direct_counts: dict[int, int] = {}
    for u in users:
        if u.manager_id:
            direct_counts[u.manager_id] = direct_counts.get(u.manager_id, 0) + 1
    return [OrgNode(**UserBrief.of(u).model_dump(), manager_id=u.manager_id, direct_count=direct_counts.get(u.id, 0))
            for u in users]


@router.get("/org/my-team", response_model=list[OrgNode])
def my_team(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ids = hierarchy.subordinate_ids(db, user.id)
    if not ids:
        return []
    users = list(db.scalars(select(User).where(User.id.in_(ids)).order_by(User.full_name)))
    direct_counts: dict[int, int] = {}
    for u in users:
        if u.manager_id:
            direct_counts[u.manager_id] = direct_counts.get(u.manager_id, 0) + 1
    return [OrgNode(**UserBrief.of(u).model_dump(), manager_id=u.manager_id, direct_count=direct_counts.get(u.id, 0))
            for u in users]


@router.post("/org/reporting-lines", response_model=Message)
def set_reporting_line(body: ReportingLineIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, body.user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    manager = db.get(User, body.manager_id) if body.manager_id else None
    if body.manager_id and manager is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Manager not found")
    old = user.manager_id
    hierarchy.set_manager(db, user, manager)
    audit(db, actor, "org.reporting_line_changed", "user", user.id, {"from": old, "to": body.manager_id})
    db.commit()
    return Message(message="Reporting line updated")
