"""Organization email-domain policy helpers."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Organization

VENXR_ORGANIZATION_SLUG = "venxr"
VENXR_EMAIL_DOMAIN = "venxr.tech"


def organization_email_domain(organization: Organization) -> str | None:
    if organization.slug == VENXR_ORGANIZATION_SLUG:
        return VENXR_EMAIL_DOMAIN
    return organization.email_domain


def organization_for_email(db: Session, email: str) -> Organization | None:
    domain = email.rsplit("@", 1)[-1].lower()
    query = select(Organization).where(Organization.is_active.is_(True))
    if domain == VENXR_EMAIL_DOMAIN:
        query = query.where(Organization.slug == VENXR_ORGANIZATION_SLUG)
    else:
        query = query.where(
            func.lower(Organization.email_domain) == domain,
            Organization.slug != VENXR_ORGANIZATION_SLUG,
        )
    return db.scalar(query)
