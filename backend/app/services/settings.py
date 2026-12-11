from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CompanySettings, Organization


def get_company_settings(db: Session) -> CompanySettings:
    """Return the active tenant's settings row, creating it with defaults if needed."""
    tenant_id = db.info.get("tenant_id")
    if tenant_id is None:
        raise RuntimeError("Tenant context is required to load company settings")
    settings = db.scalar(select(CompanySettings).where(CompanySettings.tenant_id == tenant_id))
    if settings is None:
        organization = db.get(Organization, tenant_id)
        settings = CompanySettings(
            tenant_id=tenant_id,
            company_name=organization.name if organization else "Company",
        )
        db.add(settings)
        db.flush()
    return settings


def weekend_days(db: Session) -> set[int]:
    raw = get_company_settings(db).weekend_days or ""
    return {int(x) for x in raw.split(",") if x.strip().isdigit()}
