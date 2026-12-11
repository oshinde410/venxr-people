"""Add native Wi-Fi access-point verification and in-app presence tracking.

Revision ID: c8d31f4a902e
Revises: b5e2c7a91d40
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8d31f4a902e"
down_revision: Union[str, Sequence[str], None] = "b5e2c7a91d40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("offices") as batch:
        batch.add_column(sa.Column("wifi_min_rssi", sa.Integer(), nullable=False, server_default=sa.text("-70")))
        batch.create_check_constraint("ck_offices_wifi_min_rssi", "wifi_min_rssi BETWEEN -90 AND -30")

    with op.batch_alter_table("company_settings") as batch:
        batch.add_column(sa.Column(
            "presence_check_interval_minutes", sa.Integer(), nullable=False, server_default=sa.text("5"),
        ))
        batch.create_check_constraint(
            "ck_company_settings_presence_interval", "presence_check_interval_minutes BETWEEN 2 AND 30",
        )

    op.add_column("users", sa.Column("location_monitoring_consent_version", sa.Integer(), nullable=True))
    op.add_column("attendance_sessions", sa.Column("check_in_verified_by", sa.String(10), nullable=True))
    op.add_column("attendance_sessions", sa.Column("last_presence_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "office_networks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("office_id", sa.Integer(), nullable=False),
        sa.Column("ssid", sa.String(32), nullable=False),
        sa.Column("bssid", sa.String(17), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(ssid) BETWEEN 1 AND 32", name="ck_office_networks_ssid_length"),
        sa.CheckConstraint("length(bssid) = 17", name="ck_office_networks_bssid_length"),
        sa.UniqueConstraint("tenant_id", "bssid", name="uq_office_networks_tenant_bssid"),
        sa.ForeignKeyConstraint(["tenant_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["office_id"], ["offices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_office_networks_tenant_id", "office_networks", ["tenant_id"])
    op.create_index("ix_office_networks_office_id", "office_networks", ["office_id"])

    op.create_table(
        "presence_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tenant_id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("sampled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.String(12), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.CheckConstraint("result IN ('INSIDE', 'OUTSIDE', 'UNKNOWN')", name="ck_presence_samples_result"),
        sa.CheckConstraint("source IN ('GPS', 'WIFI', 'NONE')", name="ck_presence_samples_source"),
        sa.ForeignKeyConstraint(["tenant_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["attendance_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_presence_samples_tenant_id", "presence_samples", ["tenant_id"])
    op.create_index("ix_presence_samples_user_id", "presence_samples", ["user_id"])
    op.create_index("ix_presence_samples_session_time", "presence_samples", ["session_id", "sampled_at"])


def downgrade() -> None:
    op.drop_index("ix_presence_samples_session_time", table_name="presence_samples")
    op.drop_index("ix_presence_samples_user_id", table_name="presence_samples")
    op.drop_index("ix_presence_samples_tenant_id", table_name="presence_samples")
    op.drop_table("presence_samples")
    op.drop_index("ix_office_networks_office_id", table_name="office_networks")
    op.drop_index("ix_office_networks_tenant_id", table_name="office_networks")
    op.drop_table("office_networks")
    op.drop_column("attendance_sessions", "last_presence_at")
    op.drop_column("attendance_sessions", "check_in_verified_by")
    op.drop_column("users", "location_monitoring_consent_version")
    with op.batch_alter_table("offices") as batch:
        batch.drop_constraint("ck_offices_wifi_min_rssi", type_="check")
        batch.drop_column("wifi_min_rssi")
    with op.batch_alter_table("company_settings") as batch:
        batch.drop_constraint("ck_company_settings_presence_interval", type_="check")
        batch.drop_column("presence_check_interval_minutes")
