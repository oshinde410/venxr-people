"""Shared helpers for approval queues (leave, WFH, expenses, regularisation)."""
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models import User
from app.services import hierarchy


def restrict_to_approvable(db: Session, actor: User, query: Select, user_column) -> tuple[Select, set[int]]:
    """Limit a query of requests to those the actor may decide.

    Admins see everyone except themselves. Managers see their direct and indirect reports
    (indirect so a skip-level manager can step in when the direct manager is on leave).
    Returns the query and the set of the actor's direct report IDs (for UI labelling).
    """
    direct = hierarchy.direct_report_ids(db, actor.id)
    if actor.is_admin:
        return query.where(user_column != actor.id), direct
    return query.where(user_column.in_(hierarchy.subordinate_ids(db, actor.id) or {-1})), direct
