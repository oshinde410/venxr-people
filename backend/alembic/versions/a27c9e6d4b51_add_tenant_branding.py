"""Add tenant-owned logo and login background references.

Revision ID: a27c9e6d4b51
Revises: 3af70544c1ac
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a27c9e6d4b51"
down_revision: Union[str, Sequence[str], None] = "3af70544c1ac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("company_settings") as batch:
        batch.add_column(sa.Column("logo_file_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("login_background_file_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_company_settings_logo_file", "stored_files", ["logo_file_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_company_settings_login_background_file", "stored_files", ["login_background_file_id"], ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("company_settings") as batch:
        batch.drop_constraint("fk_company_settings_login_background_file", type_="foreignkey")
        batch.drop_constraint("fk_company_settings_logo_file", type_="foreignkey")
        batch.drop_column("login_background_file_id")
        batch.drop_column("logo_file_id")
