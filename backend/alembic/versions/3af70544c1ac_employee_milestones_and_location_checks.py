"""Add profile milestones and in-app office location samples.

Revision ID: 3af70544c1ac
Revises: 0dd5422f187f
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3af70544c1ac"
down_revision: Union[str, Sequence[str], None] = "0dd5422f187f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("birth_date", sa.Date(), nullable=True))
    op.add_column(
        "users",
        sa.Column("location_monitoring_consent_at", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("company_settings") as batch:
        batch.add_column(
            sa.Column(
                "location_check_interval_hours", sa.Integer(), nullable=False,
                server_default=sa.text("2"),
            )
        )
        batch.alter_column("location_check_interval_hours", server_default=None)
        batch.create_check_constraint(
            "ck_company_settings_location_interval",
            "location_check_interval_hours BETWEEN 1 AND 8",
        )
    op.add_column(
        "attendance_sessions",
        sa.Column("last_location_check_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "location_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.String(12), nullable=False),
        sa.Column("consecutive_outside", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "result IN ('INSIDE', 'OUTSIDE', 'UNKNOWN')", name="ck_location_checks_result",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["attendance_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_location_checks_tenant_id", "location_checks", ["tenant_id"])
    op.create_index(
        "ix_location_checks_session_time", "location_checks", ["session_id", "checked_at"],
    )
    op.create_table(
        "milestone_emails",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(24), nullable=False),
        sa.Column("event_year", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "tenant_id", "user_id", "event_type", "event_year",
            name="uq_milestone_email_event",
        ),
    )
    op.create_index("ix_milestone_emails_tenant_id", "milestone_emails", ["tenant_id"])
    op.create_index("ix_milestone_emails_status", "milestone_emails", ["status"])


def downgrade() -> None:
    op.drop_index("ix_milestone_emails_status", table_name="milestone_emails")
    op.drop_index("ix_milestone_emails_tenant_id", table_name="milestone_emails")
    op.drop_table("milestone_emails")
    op.drop_index("ix_location_checks_session_time", table_name="location_checks")
    op.drop_index("ix_location_checks_tenant_id", table_name="location_checks")
    op.drop_table("location_checks")
    op.drop_column("attendance_sessions", "last_location_check_at")
    with op.batch_alter_table("company_settings") as batch:
        batch.drop_constraint("ck_company_settings_location_interval", type_="check")
        batch.drop_column("location_check_interval_hours")
    op.drop_column("users", "birth_date")
    op.drop_column("users", "location_monitoring_consent_at")
