"""Add four-corner office geofences.

Revision ID: b5e2c7a91d40
Revises: f27c84d13a62
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b5e2c7a91d40"
down_revision: Union[str, Sequence[str], None] = "f27c84d13a62"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("offices") as batch:
        batch.add_column(sa.Column(
            "geofence_type", sa.String(10), nullable=False, server_default=sa.text("'CIRCLE'"),
        ))
        batch.add_column(sa.Column("boundary", sa.JSON(), nullable=True))
        batch.add_column(sa.Column(
            "boundary_buffer_m", sa.Integer(), nullable=False, server_default=sa.text("20"),
        ))
        batch.create_check_constraint("ck_offices_geofence_type", "geofence_type IN ('CIRCLE', 'POLYGON')")
        batch.create_check_constraint("ck_offices_boundary_buffer", "boundary_buffer_m BETWEEN 0 AND 200")


def downgrade() -> None:
    with op.batch_alter_table("offices") as batch:
        batch.drop_constraint("ck_offices_boundary_buffer", type_="check")
        batch.drop_constraint("ck_offices_geofence_type", type_="check")
        batch.drop_column("boundary_buffer_m")
        batch.drop_column("boundary")
        batch.drop_column("geofence_type")
