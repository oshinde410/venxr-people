"""Support consented foreground geofence check-in and checkout.

Revision ID: b6c1a8d24e90
Revises: c8d31f4a902e
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b6c1a8d24e90"
down_revision: Union[str, Sequence[str], None] = "c8d31f4a902e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("auto_attendance_consent_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column(
            "suppress_auto_checkin_until_exit",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ))

    with op.batch_alter_table("attendance_sessions") as batch:
        batch.add_column(sa.Column("auto_geofence_outside_since", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("auto_geofence_last_sample_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("attendance_sessions") as batch:
        batch.drop_column("auto_geofence_last_sample_at")
        batch.drop_column("auto_geofence_outside_since")

    with op.batch_alter_table("users") as batch:
        batch.drop_column("suppress_auto_checkin_until_exit")
        batch.drop_column("auto_attendance_consent_at")
