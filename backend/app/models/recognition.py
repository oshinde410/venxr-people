"""Badges and badge awards / peer nominations."""
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, UTCDateTime, utcnow
from app.enums import BadgeAwardStatus
from app.models._common import TenantScoped, enum_col
from app.models.core import User


class Badge(TenantScoped, Base):
    __tablename__ = "badges"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_badge_tenant_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    icon: Mapped[str] = mapped_column(String(40))  # key into the app's outlined icon set
    description: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class BadgeAward(TenantScoped, Base):
    __tablename__ = "badge_awards"

    id: Mapped[int] = mapped_column(primary_key=True)
    badge_id: Mapped[int] = mapped_column(ForeignKey("badges.id", ondelete="CASCADE"))
    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    given_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    citation: Mapped[str] = mapped_column(Text)
    status: Mapped[BadgeAwardStatus] = mapped_column(enum_col(BadgeAwardStatus))
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    badge: Mapped[Badge] = relationship(lazy="joined")
    recipient: Mapped[User] = relationship(foreign_keys=[recipient_id], lazy="joined")
    given_by: Mapped[User | None] = relationship(foreign_keys=[given_by_id], lazy="joined")
