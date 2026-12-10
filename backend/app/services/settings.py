from sqlalchemy.orm import Session

from app.models import CompanySettings


def get_company_settings(db: Session) -> CompanySettings:
    """Return the single settings row, creating it with defaults on first use."""
    settings = db.get(CompanySettings, 1)
    if settings is None:
        settings = CompanySettings(id=1)
        db.add(settings)
        db.flush()
    return settings


def weekend_days(db: Session) -> set[int]:
    raw = get_company_settings(db).weekend_days or ""
    return {int(x) for x in raw.split(",") if x.strip().isdigit()}
