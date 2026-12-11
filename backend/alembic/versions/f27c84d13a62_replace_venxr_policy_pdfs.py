"""Publish the supplied Venxr leave and WFH policy PDFs.

Revision ID: f27c84d13a62
Revises: d11a4d5c81b2
"""
from datetime import datetime, timezone
import hashlib
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f27c84d13a62"
down_revision: Union[str, Sequence[str], None] = "d11a4d5c81b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


POLICY_ASSETS = Path(__file__).resolve().parents[2] / "assets" / "policies"
POLICIES = (
    ("Leave Policy (demo)", "Leave", "Employee_Leave_Policy_Venxr.pdf"),
    ("Work From Home Policy (demo)", "WFH", "WFH_Policy_Venxr.pdf"),
)


def upgrade() -> None:
    bind = op.get_bind()
    organization_id = bind.execute(
        sa.text("SELECT id FROM organizations WHERE slug = :slug"),
        {"slug": "venxr"},
    ).scalar_one_or_none()
    if organization_id is None:
        raise RuntimeError("The default Venxr organization is missing.")

    metadata = sa.MetaData()
    stored_files = sa.Table("stored_files", metadata, autoload_with=bind)
    policy_versions = sa.Table("policy_versions", metadata, autoload_with=bind)
    now = datetime.now(timezone.utc)

    for title, category, filename in POLICIES:
        policy_id = bind.execute(
            sa.text(
                "SELECT id FROM policy_documents "
                "WHERE tenant_id = :tenant_id AND title = :title AND category = :category"
            ),
            {"tenant_id": organization_id, "title": title, "category": category},
        ).scalar_one_or_none()
        if policy_id is None:
            continue

        data = (POLICY_ASSETS / filename).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        current = bind.execute(
            sa.text(
                "SELECT pv.version_no, pv.uploaded_by_id, sf.sha256 "
                "FROM policy_versions pv JOIN stored_files sf ON sf.id = pv.file_id "
                "WHERE pv.policy_id = :policy_id ORDER BY pv.version_no DESC LIMIT 1"
            ),
            {"policy_id": policy_id},
        ).first()
        if current is not None and current.sha256 == digest:
            continue

        version_no = (current.version_no if current else 0) + 1
        uploader_id = current.uploaded_by_id if current else None
        file_result = bind.execute(
            stored_files.insert().values(
                tenant_id=organization_id,
                owner_id=uploader_id,
                filename=filename,
                content_type="application/pdf",
                size_bytes=len(data),
                sha256=digest,
                data=data,
                created_at=now,
            )
        )
        file_id = file_result.inserted_primary_key[0]
        bind.execute(
            policy_versions.insert().values(
                tenant_id=organization_id,
                policy_id=policy_id,
                version_no=version_no,
                file_id=file_id,
                effective_date=now.date(),
                change_note="Updated with the supplied Venxr policy PDF",
                uploaded_by_id=uploader_id,
                created_at=now,
            )
        )


def downgrade() -> None:
    # Keep published policy versions as durable business history.
    pass
