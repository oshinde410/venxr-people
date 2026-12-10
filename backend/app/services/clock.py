"""Time helpers. Attendance "days" are counted in the company's timezone (IST by default).

Tests replace `now_utc` to freeze time.
"""
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def company_tz(db: Session) -> ZoneInfo:
    from app.services.settings import get_company_settings

    return ZoneInfo(get_company_settings(db).timezone)


def local_date(dt: datetime, tz: ZoneInfo) -> date:
    return dt.astimezone(tz).date()


def today_local(db: Session) -> date:
    return local_date(now_utc(), company_tz(db))
