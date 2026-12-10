"""Goals / KRAs and progress updates (module M9). Feeds the appraisal form (M8).

Agreement: whoever proposes a goal (employee or manager), the *other* side agrees to it.
Weightages of a person's active goals in the same cycle may not exceed 100%.
"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_manager_or_admin
from app.enums import GoalStatus
from app.models import AppraisalCycle, Goal, GoalUpdate, User
from app.schemas.common import UserBrief
from app.services import clock, hierarchy
from app.services.notify import audit, notify

router = APIRouter(prefix="/api/goals", tags=["goals"])


class GoalIn(BaseModel):
    user_id: int | None = None   # omit to create for yourself
    cycle_id: int | None = None
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    weightage: int = Field(ge=1, le=100)
    target_date: date | None = None


class GoalEdit(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    weightage: int = Field(ge=1, le=100)
    target_date: date | None = None


class ProgressIn(BaseModel):
    progress_pct: int = Field(ge=0, le=100)
    note: str | None = Field(default=None, max_length=1000)


class GoalOut(BaseModel):
    id: int
    user: UserBrief
    cycle_id: int | None
    title: str
    description: str | None
    weightage: int
    target_date: date | None
    progress_pct: int
    status: str
    proposed_by_self: bool
    can_agree: bool
    updates: list[dict]
    created_at: datetime


def _is_manager(db: Session, actor: User, owner: User) -> bool:
    return actor.is_admin or hierarchy.is_manager_of(db, actor, owner)


def _out(db: Session, g: Goal, actor: User) -> GoalOut:
    proposed_by_self = g.created_by_id == g.user_id
    if g.status != GoalStatus.PROPOSED:
        can_agree = False
    elif proposed_by_self:
        can_agree = actor.id != g.user_id and _is_manager(db, actor, g.user)
    else:
        can_agree = actor.id == g.user_id
    return GoalOut(id=g.id, user=UserBrief.of(g.user), cycle_id=g.cycle_id, title=g.title, description=g.description,
                   weightage=g.weightage, target_date=g.target_date, progress_pct=g.progress_pct, status=g.status,
                   proposed_by_self=proposed_by_self, can_agree=can_agree,
                   updates=[{"progress_pct": u.progress_pct, "note": u.note,
                             "author": u.author.full_name if u.author else None,
                             "created_at": u.created_at.isoformat()} for u in g.updates[:10]],
                   created_at=g.created_at)


def _check_weightage(db: Session, user_id: int, cycle_id: int | None, weightage: int, exclude_id: int | None = None):
    query = select(func.coalesce(func.sum(Goal.weightage), 0)).where(
        Goal.user_id == user_id, Goal.status != GoalStatus.DROPPED,
        Goal.cycle_id.is_(None) if cycle_id is None else Goal.cycle_id == cycle_id)
    if exclude_id:
        query = query.where(Goal.id != exclude_id)
    used = db.scalar(query) or 0
    if used + weightage > 100:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Total weightage would be {used + weightage}%. Only {100 - used}% is left for this period.")


def _goal_or_404(db: Session, goal_id: int, actor: User) -> Goal:
    g = db.get(Goal, goal_id)
    if g is None or not hierarchy.can_view_user(db, actor, g.user):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
    return g


@router.get("/me", response_model=list[GoalOut])
def my_goals(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Goal).where(Goal.user_id == user.id).order_by(Goal.status, Goal.weightage.desc()))
    return [_out(db, g, user) for g in rows]


@router.get("/team", response_model=list[GoalOut])
def team_goals(actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    team = hierarchy.subordinate_ids(db, actor.id)
    if not team:
        return []
    rows = db.scalars(select(Goal).where(Goal.user_id.in_(team), Goal.status != GoalStatus.DROPPED)
                      .order_by(Goal.user_id, Goal.weightage.desc()))
    return [_out(db, g, actor) for g in rows]


@router.get("/user/{user_id}", response_model=list[GoalOut])
def user_goals(user_id: int, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owner = db.get(User, user_id)
    if owner is None or not hierarchy.can_view_user(db, actor, owner):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    return [_out(db, g, actor) for g in db.scalars(select(Goal).where(Goal.user_id == user_id))]


@router.post("", response_model=GoalOut, status_code=201)
def create_goal(body: GoalIn, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    owner = actor if body.user_id in (None, actor.id) else db.get(User, body.user_id)
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    if owner.id != actor.id and not hierarchy.is_manager_of(db, actor, owner):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can only set goals for yourself or your reports")
    if body.cycle_id and db.get(AppraisalCycle, body.cycle_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Appraisal cycle not found")
    _check_weightage(db, owner.id, body.cycle_id, body.weightage)
    goal = Goal(user_id=owner.id, cycle_id=body.cycle_id, title=body.title.strip(), description=body.description,
                weightage=body.weightage, target_date=body.target_date, created_by_id=actor.id)
    db.add(goal)
    db.flush()
    if owner.id == actor.id:
        if owner.manager_id:
            notify(db, owner.manager_id, "Goal proposed", f"{owner.full_name} proposed: {goal.title}", "/goals")
    else:
        notify(db, owner.id, "New goal from your manager", f"{actor.full_name} proposed: {goal.title}", "/goals")
    audit(db, actor, "goal.proposed", "goal", goal.id)
    db.commit()
    return _out(db, goal, actor)


@router.put("/{goal_id}", response_model=GoalOut)
def edit_goal(goal_id: int, body: GoalEdit, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = _goal_or_404(db, goal_id, actor)
    if g.status != GoalStatus.PROPOSED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Agreed goals cannot be edited")
    _check_weightage(db, g.user_id, g.cycle_id, body.weightage, exclude_id=g.id)
    for field, value in body.model_dump().items():
        setattr(g, field, value)
    db.commit()
    return _out(db, g, actor)


@router.post("/{goal_id}/agree", response_model=GoalOut)
def agree(goal_id: int, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = _goal_or_404(db, goal_id, actor)
    if not _out(db, g, actor).can_agree:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The other party has to agree to this goal")
    g.status, g.agreed_by_id, g.agreed_at = GoalStatus.AGREED, actor.id, clock.now_utc()
    if g.created_by_id and g.created_by_id != actor.id:
        notify(db, g.created_by_id, "Goal agreed", f"{actor.full_name} agreed to: {g.title}", "/goals")
    audit(db, actor, "goal.agreed", "goal", g.id)
    db.commit()
    return _out(db, g, actor)


@router.post("/{goal_id}/progress", response_model=GoalOut)
def update_progress(goal_id: int, body: ProgressIn, actor: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    g = _goal_or_404(db, goal_id, actor)
    if g.status not in (GoalStatus.AGREED, GoalStatus.COMPLETED):
        raise HTTPException(status.HTTP_409_CONFLICT, "Progress can be updated once the goal is agreed")
    g.progress_pct = body.progress_pct
    g.status = GoalStatus.COMPLETED if body.progress_pct == 100 else GoalStatus.AGREED
    g.updates.append(GoalUpdate(author_id=actor.id, progress_pct=body.progress_pct, note=body.note))
    db.commit()
    db.refresh(g)
    return _out(db, g, actor)


@router.post("/{goal_id}/drop", response_model=GoalOut)
def drop_goal(goal_id: int, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    g = _goal_or_404(db, goal_id, actor)
    proposer_withdrawing = g.status == GoalStatus.PROPOSED and g.created_by_id == actor.id
    if not (proposer_withdrawing or (actor.id != g.user_id and _is_manager(db, actor, g.user))):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the manager can drop an agreed goal")
    g.status = GoalStatus.DROPPED
    audit(db, actor, "goal.dropped", "goal", g.id)
    db.commit()
    return _out(db, g, actor)
