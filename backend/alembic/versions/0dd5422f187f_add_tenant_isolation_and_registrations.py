"""Add organization tenants, registration approval, and Google identity fields.

Revision ID: 0dd5422f187f
Revises: 117107b95253
"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.config import get_settings

revision: str = "0dd5422f187f"
down_revision: Union[str, Sequence[str], None] = "117107b95253"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TENANT_TABLES = (
    "appraisal_cycles", "appraisals", "attendance_sessions", "audit_logs", "badge_awards",
    "badges", "company_settings", "departments", "expense_claims", "goal_updates", "goals",
    "holidays", "leave_balances", "leave_requests", "leave_types", "notifications", "offices",
    "policy_acknowledgements", "policy_documents", "policy_versions", "regularisation_requests",
    "stored_files", "users", "wfh_dates", "wfh_requests",
)

TENANT_UNIQUES = {
    "badges": (("name",), ("tenant_id", "name"), "uq_badge_tenant_name"),
    "company_settings": (None, ("tenant_id",), "uq_company_settings_tenant"),
    "departments": (("name",), ("tenant_id", "name"), "uq_department_tenant_name"),
    "holidays": (("date",), ("tenant_id", "date"), "uq_holiday_tenant_date"),
    "leave_types": (("code",), ("tenant_id", "code"), "uq_leave_type_tenant_code"),
}

SQLITE_NAMING = {"uq": "uq_%(table_name)s_%(column_0_name)s"}


def _create_venxr_organization() -> None:
    bind = op.get_bind()
    existing_name = bind.execute(
        sa.text("SELECT company_name FROM company_settings WHERE id = 1")
    ).scalar_one_or_none()
    domain = get_settings().allowed_email_domain.strip().lower() or None
    if domain is None:
        current_emails = bind.execute(sa.text("SELECT email FROM users")).scalars()
        domains = {
            email.rsplit("@", 1)[-1].strip().lower()
            for email in current_emails if "@" in email
        }
        domain = next(iter(domains)) if len(domains) == 1 else None

    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("email_domain", sa.String(253), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_organizations_slug", "organizations", ["slug"], unique=True)
    op.create_index("ix_organizations_email_domain", "organizations", ["email_domain"], unique=True)
    op.get_bind().execute(
        sa.text(
            "INSERT INTO organizations (id, name, slug, email_domain, is_active, created_at) "
            "VALUES (1, :name, 'venxr', :domain, true, :created_at)"
        ),
        {
            "name": existing_name or "Venxr",
            "domain": domain,
            "created_at": datetime.now(timezone.utc),
        },
    )


def _scope_table(table: str) -> None:
    op.add_column(table, sa.Column("tenant_id", sa.Integer(), nullable=True))
    op.execute(sa.text(f'UPDATE "{table}" SET tenant_id = 1 WHERE tenant_id IS NULL'))

    dialect = op.get_bind().dialect.name
    with op.batch_alter_table(
        table,
        naming_convention=SQLITE_NAMING if dialect == "sqlite" else None,
    ) as batch:
        old_unique = TENANT_UNIQUES.get(table)
        if old_unique:
            old_columns, new_columns, new_name = old_unique
            if old_columns:
                if dialect == "sqlite":
                    old_name = f"uq_{table}_{old_columns[0]}"
                else:
                    old_name = f"{table}_{old_columns[0]}_key"
                batch.drop_constraint(old_name, type_="unique")

        batch.alter_column(
            "tenant_id", existing_type=sa.Integer(), nullable=False,
        )
        batch.create_foreign_key(
            f"fk_{table}_tenant_organizations",
            "organizations",
            ["tenant_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index(f"ix_{table}_tenant_id", ["tenant_id"], unique=False)
        if old_unique:
            batch.create_unique_constraint(new_name, list(new_columns))


def upgrade() -> None:
    _create_venxr_organization()

    op.add_column("users", sa.Column("google_sub", sa.String(255), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "approval_status", sa.String(20), nullable=False,
            server_default=sa.text("'APPROVED'"),
        ),
    )
    op.add_column("users", sa.Column("approved_by_id", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("rejection_reason", sa.Text(), nullable=True))

    for table in TENANT_TABLES:
        _scope_table(table)

    with op.batch_alter_table("users") as batch:
        batch.create_index("ix_users_google_sub", ["google_sub"], unique=True)
        batch.create_index("ix_users_approval_status", ["approval_status"], unique=False)
        batch.create_foreign_key(
            "fk_users_approved_by", "users", ["approved_by_id"], ["id"], ondelete="SET NULL",
        )


def _ensure_single_tenant(bind) -> None:
    non_default_user_data = bind.execute(sa.text(
        "SELECT COUNT(*) FROM users WHERE approval_status != 'APPROVED' "
        "OR google_sub IS NOT NULL OR approved_by_id IS NOT NULL "
        "OR approved_at IS NOT NULL OR rejection_reason IS NOT NULL"
    )).scalar_one()
    if non_default_user_data:
        raise RuntimeError(
            "Cannot downgrade tenant migration: registration or Google identity data would be lost."
        )
    for table in TENANT_TABLES:
        rows = bind.execute(
            sa.text(f'SELECT COUNT(*) FROM "{table}" WHERE tenant_id != 1')
        ).scalar_one()
        if rows:
            raise RuntimeError(
                f"Cannot downgrade tenant migration: {table} contains data outside Venxr."
            )
    for table, (old_columns, _new_columns, _name) in TENANT_UNIQUES.items():
        if not old_columns:
            continue
        columns = ", ".join(f'"{column}"' for column in old_columns)
        duplicate = bind.execute(sa.text(
            f'SELECT 1 FROM "{table}" GROUP BY {columns} HAVING COUNT(*) > 1 LIMIT 1'
        )).first()
        if duplicate:
            raise RuntimeError(
                f"Cannot downgrade tenant migration: {table} has values duplicated across organizations."
            )


def _unscope_table(table: str) -> None:
    dialect = op.get_bind().dialect.name
    with op.batch_alter_table(
        table,
        naming_convention=SQLITE_NAMING if dialect == "sqlite" else None,
    ) as batch:
        batch.drop_constraint(f"fk_{table}_tenant_organizations", type_="foreignkey")
        batch.drop_index(f"ix_{table}_tenant_id")
        tenant_unique = TENANT_UNIQUES.get(table)
        if tenant_unique:
            old_columns, new_columns, new_name = tenant_unique
            batch.drop_constraint(new_name, type_="unique")
            if old_columns:
                old_name = (
                    f"uq_{table}_{old_columns[0]}" if dialect == "sqlite"
                    else f"{table}_{old_columns[0]}_key"
                )
                batch.create_unique_constraint(old_name, list(old_columns))
        batch.drop_column("tenant_id")


def downgrade() -> None:
    bind = op.get_bind()
    _ensure_single_tenant(bind)

    with op.batch_alter_table(
        "users",
        naming_convention=SQLITE_NAMING if bind.dialect.name == "sqlite" else None,
    ) as batch:
        batch.drop_constraint("fk_users_approved_by", type_="foreignkey")
        batch.drop_index("ix_users_google_sub")
        batch.drop_index("ix_users_approval_status")
        batch.drop_column("rejection_reason")
        batch.drop_column("approved_at")
        batch.drop_column("approved_by_id")
        batch.drop_column("approval_status")
        batch.drop_column("google_sub")

    for table in reversed(TENANT_TABLES):
        _unscope_table(table)

    op.drop_index("ix_organizations_email_domain", table_name="organizations")
    op.drop_index("ix_organizations_slug", table_name="organizations")
    op.drop_table("organizations")
