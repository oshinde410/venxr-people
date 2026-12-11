from sqlalchemy import Enum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column


class TenantScoped:
    """Adds the owning organization to every company-owned record."""

    __tenant_scoped__ = True

    tenant_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True,
    )


def enum_col(enum_cls):
    """Store enums as plain strings (portable across SQLite and PostgreSQL)."""
    return Enum(enum_cls, native_enum=False, length=20, validate_strings=True)
