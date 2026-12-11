"""Use the Venxr work-email domain for new accounts.

Revision ID: d11a4d5c81b2
Revises: a27c9e6d4b51
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.services.organizations import VENXR_EMAIL_DOMAIN, VENXR_ORGANIZATION_SLUG


revision: str = "d11a4d5c81b2"
down_revision: Union[str, Sequence[str], None] = "a27c9e6d4b51"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    organization_id = bind.execute(
        sa.text("SELECT id FROM organizations WHERE slug = :slug"),
        {"slug": VENXR_ORGANIZATION_SLUG},
    ).scalar_one_or_none()
    if organization_id is None:
        raise RuntimeError("The default Venxr organization is missing.")

    conflicting_id = bind.execute(
        sa.text(
            "SELECT id FROM organizations WHERE lower(email_domain) = :domain AND id <> :organization_id"
        ),
        {"domain": VENXR_EMAIL_DOMAIN, "organization_id": organization_id},
    ).scalar_one_or_none()
    if conflicting_id is not None:
        raise RuntimeError(
            f"Cannot assign @{VENXR_EMAIL_DOMAIN} to Venxr; it is already assigned to another organization."
        )

    bind.execute(
        sa.text("UPDATE organizations SET email_domain = :domain WHERE id = :organization_id"),
        {"domain": VENXR_EMAIL_DOMAIN, "organization_id": organization_id},
    )


def downgrade() -> None:
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "UPDATE organizations SET email_domain = NULL "
            "WHERE slug = :slug AND email_domain = :domain"
        ),
        {"slug": VENXR_ORGANIZATION_SLUG, "domain": VENXR_EMAIL_DOMAIN},
    )
