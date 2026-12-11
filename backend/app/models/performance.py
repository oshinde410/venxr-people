"""Appraisal cycles, per-person appraisals, goals/KRAs and goal progress updates."""
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, UTCDateTime, utcnow
from app.enums import AppraisalStatus, CycleStatus, GoalStatus
from app.models._common import TenantScoped, enum_col
from app.models.core import User


class AppraisalCycle(TenantScoped, Base):
    __tablename__ = "appraisal_cycles"
    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="ck_cycle_period"),
        CheckConstraint("rating_scale_max BETWEEN 3 AND 10", name="ck_cycle_scale"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    rating_scale_max: Mapped[int] = mapped_column(Integer, default=5)
    status: Mapped[CycleStatus] = mapped_column(enum_col(CycleStatus), default=CycleStatus.DRAFT)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Appraisal(TenantScoped, Base):
    """One participant in a cycle: self-review -> manager review & rating -> closed."""

    __tablename__ = "appraisals"
    __table_args__ = (UniqueConstraint("cycle_id", "employee_id", name="uq_appraisal_participant"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    cycle_id: Mapped[int] = mapped_column(ForeignKey("appraisal_cycles.id", ondelete="CASCADE"))
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Reviewer snapshot taken when the cycle opens; re-synced if the reporting line changes.
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    status: Mapped[AppraisalStatus] = mapped_column(enum_col(AppraisalStatus), default=AppraisalStatus.PENDING_SELF)
    self_review: Mapped[str | None] = mapped_column(Text)
    self_rating: Mapped[int | None] = mapped_column(Integer)
    self_submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    manager_review: Mapped[str | None] = mapped_column(Text)
    manager_rating: Mapped[int | None] = mapped_column(Integer)
    manager_submitted_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    cycle: Mapped[AppraisalCycle] = relationship(lazy="joined")
    employee: Mapped[User] = relationship(foreign_keys=[employee_id], lazy="joined")
    reviewer: Mapped[User | None] = relationship(foreign_keys=[reviewer_id], lazy="joined")


class Goal(TenantScoped, Base):
    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint("weightage BETWEEN 1 AND 100", name="ck_goal_weightage"),
        CheckConstraint("progress_pct BETWEEN 0 AND 100", name="ck_goal_progress"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    cycle_id: Mapped[int | None] = mapped_column(ForeignKey("appraisal_cycles.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    weightage: Mapped[int] = mapped_column(Integer)
    target_date: Mapped[date | None] = mapped_column(Date)
    progress_pct: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[GoalStatus] = mapped_column(enum_col(GoalStatus), default=GoalStatus.PROPOSED)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    agreed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    agreed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(foreign_keys=[user_id], lazy="joined")
    updates: Mapped[list["GoalUpdate"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", lazy="selectin",
        order_by="GoalUpdate.created_at.desc()",
    )


class GoalUpdate(TenantScoped, Base):
    __tablename__ = "goal_updates"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"))
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    progress_pct: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    goal: Mapped[Goal] = relationship(back_populates="updates")
    author: Mapped[User | None] = relationship(lazy="joined")
