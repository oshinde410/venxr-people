"""Reporting-line logic. The org chart is an adjacency list (users.manager_id).

Rules used across modules:
  * Admins (Super-admin, HR) can see and act on everyone.
  * A manager can see/approve for anyone below them in the chain (direct + indirect reports).
  * Nobody can approve their own request.
"""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.enums import ADMIN_ROLES, Role
from app.models import User

MAX_DEPTH = 50  # guards against corrupted data ever causing an infinite loop


def admin_user_ids(db: Session) -> list[int]:
    return list(db.scalars(
        select(User.id).where(User.role.in_(list(ADMIN_ROLES)), User.is_active.is_(True))
    ))


def manager_chain_ids(db: Session, user: User) -> list[int]:
    """IDs of the user's managers, nearest first."""
    chain, current_id, seen = [], user.manager_id, {user.id}
    while current_id and current_id not in seen and len(chain) < MAX_DEPTH:
        chain.append(current_id)
        seen.add(current_id)
        current_id = db.scalar(select(User.manager_id).where(User.id == current_id))
    return chain


def subordinate_ids(db: Session, manager_id: int, include_inactive: bool = False) -> set[int]:
    """All direct and indirect reports of `manager_id` (breadth-first)."""
    result: set[int] = set()
    frontier = [manager_id]
    for _ in range(MAX_DEPTH):
        if not frontier:
            break
        query = select(User.id).where(User.manager_id.in_(frontier))
        if not include_inactive:
            query = query.where(User.is_active.is_(True))
        children = [uid for uid in db.scalars(query) if uid not in result and uid != manager_id]
        result.update(children)
        frontier = children
    return result


def direct_report_ids(db: Session, manager_id: int) -> set[int]:
    return set(db.scalars(select(User.id).where(User.manager_id == manager_id, User.is_active.is_(True))))


def is_manager_of(db: Session, actor: User, target: User) -> bool:
    return actor.id in manager_chain_ids(db, target)


def can_view_user(db: Session, actor: User, target: User) -> bool:
    return actor.is_admin or actor.id == target.id or is_manager_of(db, actor, target)


def can_approve_for(db: Session, actor: User, requester: User) -> bool:
    if actor.id == requester.id:
        return False
    if actor.is_admin:
        return True
    return actor.role == Role.MANAGER and is_manager_of(db, actor, requester)


def ensure_can_approve(db: Session, actor: User, requester: User) -> None:
    if actor.id == requester.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot approve your own request")
    if not can_approve_for(db, actor, requester):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only this person's manager or HR can decide this request")


def visible_user_ids(db: Session, actor: User) -> set[int] | None:
    """Users whose team data the actor may see. None means "everyone" (admins)."""
    if actor.is_admin:
        return None
    return subordinate_ids(db, actor.id)


def would_create_cycle(db: Session, user_id: int, new_manager_id: int | None) -> bool:
    """True if making `new_manager_id` the manager of `user_id` would create a loop."""
    if new_manager_id is None:
        return False
    if new_manager_id == user_id:
        return True
    current_id, steps = new_manager_id, 0
    while current_id and steps < MAX_DEPTH:
        if current_id == user_id:
            return True
        current_id = db.scalar(select(User.manager_id).where(User.id == current_id))
        steps += 1
    return False


def set_manager(db: Session, user: User, manager: User | None) -> None:
    """Validate and apply a reporting-line change. Promotes a plain employee to MANAGER."""
    if manager is not None:
        if not manager.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "The selected manager is not an active employee")
        if would_create_cycle(db, user.id, manager.id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "This reporting line would create a loop in the org chart")
        if manager.role == Role.EMPLOYEE:
            manager.role = Role.MANAGER
    user.manager_id = manager.id if manager else None
