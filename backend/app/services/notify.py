"""In-app notifications and the audit log of sensitive actions."""
from sqlalchemy.orm import Session

from app.models import AuditLog, Notification, User


def notify(db: Session, user_id: int, title: str, body: str | None = None, link: str | None = None) -> None:
    db.add(Notification(user_id=user_id, title=title, body=body, link=link))


def notify_approvers(db: Session, requester: User, title: str, body: str, link: str) -> None:
    """Tell the direct manager; if there is none, tell all HR admins / super-admins."""
    from app.services.hierarchy import admin_user_ids

    recipients = [requester.manager_id] if requester.manager_id else admin_user_ids(db)
    for uid in recipients:
        if uid != requester.id:
            notify(db, uid, title, body, link)


def audit(db: Session, actor: User | None, action: str, entity_type: str,
          entity_id: int | None = None, details: dict | None = None) -> None:
    db.add(AuditLog(actor_id=actor.id if actor else None, action=action,
                    entity_type=entity_type, entity_id=entity_id, details=details))
