"""Appraisal cycles (module M8): self-review -> manager review & rating -> HR closes the cycle.

Visibility: an employee sees only their own appraisal (and the manager's rating only after the
cycle closes); managers see appraisals of people in their reporting chain; HR runs cycles.
Rating is done by the person's manager, not by HR (as in the assignment's access matrix).
"""
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin
from app.enums import AppraisalStatus, BadgeAwardStatus, CycleStatus, GoalStatus
from app.models import Appraisal, AppraisalCycle, BadgeAward, Goal, User
from app.schemas.common import UserBrief
from app.services import clock, hierarchy
from app.services.notify import audit, notify

router = APIRouter(prefix="/api/appraisals", tags=["appraisals"])


class CycleIn(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    period_start: date
    period_end: date
    rating_scale_max: int = Field(default=5, ge=3, le=10)
    participant_ids: list[int] | None = None   # None = every active employee

    @model_validator(mode="after")
    def check_period(self):
        if self.period_end < self.period_start:
            raise ValueError("Period end must be after period start")
        return self


class CycleOut(BaseModel):
    id: int
    name: str
    period_start: date
    period_end: date
    rating_scale_max: int
    status: str
    participants: int
    completed: int
    created_at: datetime


class AppraisalOut(BaseModel):
    id: int
    cycle: dict
    employee: UserBrief
    reviewer: UserBrief | None
    status: str
    self_review: str | None
    self_rating: int | None
    self_submitted_at: datetime | None
    manager_review: str | None
    manager_rating: int | None
    manager_submitted_at: datetime | None
    can_self_review: bool = False
    can_manager_review: bool = False


class AppraisalDetail(AppraisalOut):
    goals: list[dict]
    badges: list[dict]


class SelfReviewIn(BaseModel):
    self_review: str = Field(min_length=20, max_length=5000)
    self_rating: int = Field(ge=1, le=10)


class ManagerReviewIn(BaseModel):
    manager_review: str = Field(min_length=20, max_length=5000)
    manager_rating: int = Field(ge=1, le=10)


def _cycle_dict(c: AppraisalCycle) -> dict:
    return {"id": c.id, "name": c.name, "status": c.status, "rating_scale_max": c.rating_scale_max,
            "period_start": c.period_start.isoformat(), "period_end": c.period_end.isoformat()}


def _is_reviewer(db: Session, actor: User, a: Appraisal) -> bool:
    return actor.id != a.employee_id and (a.reviewer_id == actor.id or hierarchy.is_manager_of(db, actor, a.employee))


def _out(db: Session, a: Appraisal, actor: User, cls=AppraisalOut, **extra):
    is_self = actor.id == a.employee_id
    hide_manager_part = is_self and a.cycle.status != CycleStatus.CLOSED
    is_open = a.cycle.status == CycleStatus.OPEN
    return cls(
        id=a.id, cycle=_cycle_dict(a.cycle), employee=UserBrief.of(a.employee), reviewer=UserBrief.of(a.reviewer),
        status=a.status, self_review=a.self_review, self_rating=a.self_rating, self_submitted_at=a.self_submitted_at,
        manager_review=None if hide_manager_part else a.manager_review,
        manager_rating=None if hide_manager_part else a.manager_rating,
        manager_submitted_at=a.manager_submitted_at,
        can_self_review=is_self and is_open and a.status == AppraisalStatus.PENDING_SELF,
        can_manager_review=is_open and a.status == AppraisalStatus.PENDING_MANAGER and _is_reviewer(db, actor, a),
        **extra,
    )


def _cycle_out(db: Session, c: AppraisalCycle) -> CycleOut:
    rows = list(db.scalars(select(Appraisal).where(Appraisal.cycle_id == c.id)))
    return CycleOut(id=c.id, name=c.name, period_start=c.period_start, period_end=c.period_end,
                    rating_scale_max=c.rating_scale_max, status=c.status, participants=len(rows),
                    completed=sum(r.status == AppraisalStatus.COMPLETED for r in rows), created_at=c.created_at)


def _cycle_or_404(db: Session, cycle_id: int) -> AppraisalCycle:
    cycle = db.get(AppraisalCycle, cycle_id)
    if cycle is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cycle not found")
    return cycle


# ---------- Cycles (HR) ----------

@router.get("/cycles", response_model=list[CycleOut])
def list_cycles(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [_cycle_out(db, c) for c in db.scalars(select(AppraisalCycle).order_by(AppraisalCycle.id.desc()))]


@router.post("/cycles", response_model=CycleOut, status_code=201)
def create_cycle(body: CycleIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    cycle = AppraisalCycle(name=body.name, period_start=body.period_start, period_end=body.period_end,
                           rating_scale_max=body.rating_scale_max, created_by_id=actor.id)
    db.add(cycle)
    db.flush()
    query = select(User).where(User.is_active.is_(True))
    if body.participant_ids is not None:
        query = query.where(User.id.in_(body.participant_ids))
    people = list(db.scalars(query))
    if not people:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose at least one participant")
    for person in people:
        db.add(Appraisal(cycle_id=cycle.id, employee_id=person.id, reviewer_id=person.manager_id))
    audit(db, actor, "appraisal.cycle_created", "appraisal_cycle", cycle.id, {"participants": len(people)})
    db.commit()
    return _cycle_out(db, cycle)


@router.get("/cycles/{cycle_id}", response_model=list[AppraisalOut])
def cycle_participants(cycle_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    _cycle_or_404(db, cycle_id)
    rows = db.scalars(select(Appraisal).where(Appraisal.cycle_id == cycle_id))
    return sorted((_out(db, a, actor) for a in rows), key=lambda a: a.employee.full_name)


@router.post("/cycles/{cycle_id}/open", response_model=CycleOut)
def open_cycle(cycle_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    cycle = _cycle_or_404(db, cycle_id)
    if cycle.status != CycleStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only a draft cycle can be opened")
    cycle.status = CycleStatus.OPEN
    for a in db.scalars(select(Appraisal).where(Appraisal.cycle_id == cycle.id)):
        a.reviewer_id = a.employee.manager_id  # pick up any reporting-line changes since creation
        notify(db, a.employee_id, "Appraisal open", f"{cycle.name}: please complete your self-review.", "/appraisals")
    audit(db, actor, "appraisal.cycle_opened", "appraisal_cycle", cycle.id)
    db.commit()
    return _cycle_out(db, cycle)


@router.post("/cycles/{cycle_id}/close", response_model=CycleOut)
def close_cycle(cycle_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    cycle = _cycle_or_404(db, cycle_id)
    if cycle.status != CycleStatus.OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only an open cycle can be closed")
    cycle.status = CycleStatus.CLOSED
    for a in db.scalars(select(Appraisal).where(Appraisal.cycle_id == cycle.id)):
        notify(db, a.employee_id, "Appraisal closed", f"{cycle.name} is closed. Your results are available.",
               "/appraisals")
    audit(db, actor, "appraisal.cycle_closed", "appraisal_cycle", cycle.id)
    db.commit()
    return _cycle_out(db, cycle)


# ---------- Individual appraisals ----------

@router.get("/me", response_model=list[AppraisalOut])
def my_appraisals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Appraisal).join(AppraisalCycle).where(
        Appraisal.employee_id == user.id, AppraisalCycle.status != CycleStatus.DRAFT).order_by(Appraisal.id.desc()))
    return [_out(db, a, user) for a in rows]


@router.get("/reviews", response_model=list[AppraisalOut])
def to_review(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Appraisals of people in my reporting chain (in non-draft cycles)."""
    team = hierarchy.subordinate_ids(db, user.id)
    if not team:
        return []
    rows = db.scalars(select(Appraisal).join(AppraisalCycle).where(
        Appraisal.employee_id.in_(team), AppraisalCycle.status != CycleStatus.DRAFT).order_by(Appraisal.id.desc()))
    return [_out(db, a, user) for a in rows]


def _appraisal_for(db: Session, actor: User, appraisal_id: int) -> Appraisal:
    a = db.get(Appraisal, appraisal_id)
    if a is None or not (actor.is_admin or actor.id == a.employee_id or _is_reviewer(db, actor, a)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appraisal not found")
    if a.cycle.status == CycleStatus.DRAFT and not actor.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appraisal not found")
    return a


@router.get("/{appraisal_id}", response_model=AppraisalDetail)
def get_appraisal(appraisal_id: int, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Includes goals (M9) and badges received in the period as evidence."""
    a = _appraisal_for(db, actor, appraisal_id)
    goals = db.scalars(select(Goal).where(
        Goal.user_id == a.employee_id, Goal.status.in_([GoalStatus.AGREED, GoalStatus.COMPLETED]),
        (Goal.cycle_id == a.cycle_id) | (Goal.cycle_id.is_(None))).order_by(Goal.weightage.desc()))
    tz = clock.company_tz(db)
    start = datetime.combine(a.cycle.period_start, time.min, tz)
    end = datetime.combine(a.cycle.period_end, time.max, tz)
    badges = db.scalars(select(BadgeAward).where(
        BadgeAward.recipient_id == a.employee_id, BadgeAward.status == BadgeAwardStatus.AWARDED,
        BadgeAward.created_at.between(start, end)))
    return _out(db, a, actor, AppraisalDetail,
                goals=[{"id": g.id, "title": g.title, "weightage": g.weightage, "progress_pct": g.progress_pct,
                        "status": g.status} for g in goals],
                badges=[{"name": b.badge.name, "icon": b.badge.icon, "citation": b.citation,
                         "created_at": b.created_at.isoformat()} for b in badges])


@router.post("/{appraisal_id}/self-review", response_model=AppraisalOut)
def submit_self_review(appraisal_id: int, body: SelfReviewIn, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    a = _appraisal_for(db, user, appraisal_id)
    if a.employee_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the employee can write their self-review")
    if a.cycle.status != CycleStatus.OPEN or a.status != AppraisalStatus.PENDING_SELF:
        raise HTTPException(status.HTTP_409_CONFLICT, "Self-review is not open for this appraisal")
    if body.self_rating > a.cycle.rating_scale_max:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Rating must be between 1 and {a.cycle.rating_scale_max}")
    a.self_review, a.self_rating = body.self_review.strip(), body.self_rating
    a.self_submitted_at, a.status = clock.now_utc(), AppraisalStatus.PENDING_MANAGER
    reviewer = a.reviewer_id or user.manager_id
    if reviewer:
        notify(db, reviewer, "Self-review submitted", f"{user.full_name} is ready for your review.", "/appraisals")
    audit(db, user, "appraisal.self_review", "appraisal", a.id)
    db.commit()
    return _out(db, a, user)


@router.post("/{appraisal_id}/manager-review", response_model=AppraisalOut)
def submit_manager_review(appraisal_id: int, body: ManagerReviewIn, actor: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    a = _appraisal_for(db, actor, appraisal_id)
    if not _is_reviewer(db, actor, a):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the employee's manager can rate this appraisal")
    if a.cycle.status != CycleStatus.OPEN or a.status != AppraisalStatus.PENDING_MANAGER:
        raise HTTPException(status.HTTP_409_CONFLICT, "This appraisal is not waiting for a manager review")
    if body.manager_rating > a.cycle.rating_scale_max:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Rating must be between 1 and {a.cycle.rating_scale_max}")
    a.manager_review, a.manager_rating = body.manager_review.strip(), body.manager_rating
    a.manager_submitted_at, a.status, a.reviewer_id = clock.now_utc(), AppraisalStatus.COMPLETED, actor.id
    audit(db, actor, "appraisal.manager_review", "appraisal", a.id, {"rating": body.manager_rating})
    db.commit()
    return _out(db, a, actor)
