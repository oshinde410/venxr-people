"""Organization email-domain policy helpers."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Organization

VENXR_ORGANIZATION_SLUG = "venxr"
VENXR_EMAIL_DOMAIN = "venxr.tech"
VENXR_EMAIL_DOMAINS = (VENXR_EMAIL_DOMAIN, "venanalytics.io")


def organization_email_domains(organization: Organization) -> tuple[str, ...]:
    if organization.slug == VENXR_ORGANIZATION_SLUG:
        return VENXR_EMAIL_DOMAINS
    return (organization.email_domain,) if organization.email_domain else ()


def organization_for_email_domain(db: Session, domain: str) -> Organization | None:
    domain = domain.strip().lower().rstrip(".")
    query = select(Organization).where(Organization.is_active.is_(True))
    if domain in VENXR_EMAIL_DOMAINS:
        query = query.where(Organization.slug == VENXR_ORGANIZATION_SLUG)
    else:
        query = query.where(
            func.lower(Organization.email_domain) == domain,
            Organization.slug != VENXR_ORGANIZATION_SLUG,
        )
    return db.scalar(query)


def organization_for_email(db: Session, email: str) -> Organization | None:
    return organization_for_email_domain(db, email.rsplit("@", 1)[-1])
