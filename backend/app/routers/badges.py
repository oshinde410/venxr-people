"""Badges and recognition (module M4). Peer nominations need manager/HR approval."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin, require_manager_or_admin
from app.enums import BadgeAwardStatus, Role
from app.models import Badge, BadgeAward, User
from app.schemas.common import ORMModel, UserBrief
from app.services import clock, hierarchy
from app.services.notify import audit, notify

router = APIRouter(prefix="/api/badges", tags=["badges"])

# Must match icon names available in the app's outlined icon set.
BADGE_ICONS = {"award", "star", "trophy", "rocket", "heart", "lightbulb", "users", "target", "zap",
               "shield", "thumbs-up", "sparkles", "medal", "flame", "handshake", "crown"}


class BadgeIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    icon: str
    description: str = Field(min_length=3, max_length=500)
    is_active: bool = True


class BadgeOut(ORMModel):
    id: int
    name: str
    icon: str
    description: str
    is_active: bool


class AwardIn(BaseModel):
    badge_id: int
    recipient_id: int
    citation: str = Field(min_length=10, max_length=1000)


class AwardOut(BaseModel):
    id: int
    badge: BadgeOut
    recipient: UserBrief
    given_by: UserBrief | None
    citation: str
    status: str
    created_at: datetime

    @classmethod
    def of(cls, a: BadgeAward) -> "AwardOut":
        return cls(id=a.id, badge=BadgeOut.model_validate(a.badge), recipient=UserBrief.of(a.recipient),
                   given_by=UserBrief.of(a.given_by), citation=a.citation, status=a.status, created_at=a.created_at)


class Decision(BaseModel):
    comment: str | None = Field(default=None, max_length=500)


def _validate_icon(icon: str) -> str:
    if icon not in BADGE_ICONS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Icon must be one of: {', '.join(sorted(BADGE_ICONS))}")
    return icon


@router.get("", response_model=list[BadgeOut])
def list_badges(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.scalars(select(Badge).order_by(Badge.name)))


@router.get("/icons")
def icons(_: User = Depends(get_current_user)):
    return sorted(BADGE_ICONS)


@router.post("", response_model=BadgeOut, status_code=201)
def create_badge(body: BadgeIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    _validate_icon(body.icon)
    if db.scalar(select(Badge).where(func.lower(Badge.name) == body.name.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "A badge with this name already exists")
    badge = Badge(**body.model_dump())
    db.add(badge)
    db.flush()
    audit(db, actor, "badge.created", "badge", badge.id, body.model_dump())
    db.commit()
    return badge


@router.put("/{badge_id}", response_model=BadgeOut)
def update_badge(badge_id: int, body: BadgeIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    badge = db.get(Badge, badge_id)
    if badge is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Badge not found")
    _validate_icon(body.icon)
    for field, value in body.model_dump().items():
        setattr(badge, field, value)
    audit(db, actor, "badge.updated", "badge", badge.id, body.model_dump())
    db.commit()
    return badge


@router.post("/award", response_model=AwardOut, status_code=201)
def award(body: AwardIn, actor: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Managers and admins award directly. Employees create a nomination for approval."""
    badge = db.get(Badge, body.badge_id)
    recipient = db.get(User, body.recipient_id)
    if badge is None or not badge.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Badge not found")
    if recipient is None or not recipient.is_active:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    if recipient.id == actor.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot give a badge to yourself")

    direct = actor.role != Role.EMPLOYEE
    entry = BadgeAward(badge_id=badge.id, recipient_id=recipient.id, given_by_id=actor.id,
                       citation=body.citation.strip(),
                       status=BadgeAwardStatus.AWARDED if direct else BadgeAwardStatus.NOMINATED)
    if direct:
        entry.decided_by_id, entry.decided_at = actor.id, clock.now_utc()
    db.add(entry)
    db.flush()
    if direct:
        notify(db, recipient.id, f"You received the {badge.name} badge",
               f"{actor.full_name}: {entry.citation}", f"/people/{recipient.id}")
    else:
        approvers = [recipient.manager_id] if recipient.manager_id else hierarchy.admin_user_ids(db)
        for uid in approvers:
            if uid != actor.id:
                notify(db, uid, "Badge nomination to review",
                       f"{actor.full_name} nominated {recipient.full_name} for {badge.name}.", "/badges")
    audit(db, actor, "badge.awarded" if direct else "badge.nominated", "badge_award", entry.id)
    db.commit()
    return AwardOut.of(entry)


@router.get("/feed", response_model=list[AwardOut])
def feed(limit: int = Query(default=30, ge=1, le=100), _: User = Depends(get_current_user),
         db: Session = Depends(get_db)):
    rows = db.scalars(select(BadgeAward).where(BadgeAward.status == BadgeAwardStatus.AWARDED)
                      .order_by(BadgeAward.created_at.desc()).limit(limit))
    return [AwardOut.of(a) for a in rows]


@router.get("/me", response_model=list[AwardOut])
def my_badges(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(BadgeAward).where(BadgeAward.recipient_id == user.id,
                                               BadgeAward.status == BadgeAwardStatus.AWARDED)
                      .order_by(BadgeAward.created_at.desc()))
    return [AwardOut.of(a) for a in rows]


@router.get("/nominations/pending", response_model=list[AwardOut])
def pending_nominations(actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    query = select(BadgeAward).where(BadgeAward.status == BadgeAwardStatus.NOMINATED).order_by(BadgeAward.created_at)
    if not actor.is_admin:
        query = query.where(BadgeAward.recipient_id.in_(hierarchy.subordinate_ids(db, actor.id) or {-1}))
    return [AwardOut.of(a) for a in db.scalars(query) if a.given_by_id != actor.id]


def _decide(db: Session, actor: User, award_id: int, approve: bool) -> AwardOut:
    entry = db.get(BadgeAward, award_id)
    if entry is None or entry.status != BadgeAwardStatus.NOMINATED:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nomination not found")
    if not (actor.is_admin or hierarchy.is_manager_of(db, actor, entry.recipient)) or entry.given_by_id == actor.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the recipient's manager or HR can decide this nomination")
    entry.status = BadgeAwardStatus.AWARDED if approve else BadgeAwardStatus.REJECTED
    entry.decided_by_id, entry.decided_at = actor.id, clock.now_utc()
    if approve:
        notify(db, entry.recipient_id, f"You received the {entry.badge.name} badge",
               f"Nominated by {entry.given_by.full_name if entry.given_by else 'a colleague'}: {entry.citation}",
               f"/people/{entry.recipient_id}")
    if entry.given_by_id:
        notify(db, entry.given_by_id, f"Your nomination was {'approved' if approve else 'not approved'}",
               f"{entry.badge.name} for {entry.recipient.full_name}", "/badges")
    audit(db, actor, f"badge.nomination_{'approved' if approve else 'rejected'}", "badge_award", entry.id)
    db.commit()
    return AwardOut.of(entry)


@router.post("/nominations/{award_id}/approve", response_model=AwardOut)
def approve_nomination(award_id: int, actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    return _decide(db, actor, award_id, True)


@router.post("/nominations/{award_id}/reject", response_model=AwardOut)
def reject_nomination(award_id: int, actor: User = Depends(require_manager_or_admin), db: Session = Depends(get_db)):
    return _decide(db, actor, award_id, False)


@router.get("/leaderboard")
def leaderboard(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
                _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    today = clock.today_local(db)
    year, mon = map(int, month.split("-")) if month else (today.year, today.month)
    start = date(year, mon, 1)
    end = date(year + (mon == 12), mon % 12 + 1, 1)
    tz = clock.company_tz(db)
    start_dt = datetime.combine(start, datetime.min.time(), tz)
    end_dt = datetime.combine(end, datetime.min.time(), tz)
    rows = db.execute(select(BadgeAward.recipient_id, func.count()).where(
        BadgeAward.status == BadgeAwardStatus.AWARDED, BadgeAward.created_at >= start_dt,
        BadgeAward.created_at < end_dt).group_by(BadgeAward.recipient_id)
        .order_by(func.count().desc()).limit(10)).all()
    return [{"user": UserBrief.of(db.get(User, uid)).model_dump(), "count": count} for uid, count in rows]
