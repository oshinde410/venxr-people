"""Shared defaults for bootstrap and demo scripts."""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Badge, LeaveType
from app.services.settings import get_company_settings

# Sensible starting points — HR should edit these in the app to match Venxr's actual leave policy.
DEFAULT_LEAVE_TYPES = [
    ("CL", "Casual Leave", Decimal("8"), True),
    ("SL", "Sick Leave", Decimal("6"), True),
    ("EL", "Earned Leave", Decimal("15"), False),
]

DEFAULT_BADGES = [
    ("Customer Champion", "trophy", "Went beyond expectations for a client."),
    ("Team Player", "users", "Made the people around them better."),
    ("Innovator", "lightbulb", "Brought a new idea that worked."),
    ("Rocket Launch", "rocket", "Shipped something important, fast."),
    ("Above & Beyond", "star", "Stepped up when it mattered."),
]


def ensure_defaults(db: Session) -> list[str]:
    created = []
    get_company_settings(db)
    for code, name, quota, half in DEFAULT_LEAVE_TYPES:
        if not db.scalar(select(LeaveType).where(LeaveType.code == code)):
            db.add(LeaveType(code=code, name=name, annual_quota=quota, allow_half_day=half))
            created.append(f"leave type {code}")
    for name, icon, description in DEFAULT_BADGES:
        if not db.scalar(select(Badge).where(Badge.name == name)):
            db.add(Badge(name=name, icon=icon, description=description))
            created.append(f"badge {name}")
    db.flush()
    return created
