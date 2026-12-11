"""The Alembic migration must build exactly the schema the models describe."""
import hashlib
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def _alembic(args, db_url):
    env = {**os.environ, "DATABASE_URL": db_url}
    return subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env,
                          capture_output=True, text=True, timeout=120)


def test_migration_matches_models(tmp_path):
    database_path = tmp_path / "mig.db"
    url = f"sqlite:///{database_path.as_posix()}"
    up = _alembic(["upgrade", "head"], url)
    assert up.returncode == 0, up.stderr
    with sqlite3.connect(database_path) as connection:
        domain = connection.execute(
            "SELECT email_domain FROM organizations WHERE slug = 'venxr'"
        ).fetchone()
        assert domain == ("venxr.tech",)
    check = _alembic(["check"], url)
    assert check.returncode == 0, check.stdout + check.stderr
    down = _alembic(["downgrade", "base"], url)
    assert down.returncode == 0, down.stderr


def test_downgrade_refuses_to_delete_google_identity_data(tmp_path):
    database_path = tmp_path / "google-data.db"
    url = f"sqlite:///{database_path.as_posix()}"
    up = _alembic(["upgrade", "head"], url)
    assert up.returncode == 0, up.stderr
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO users (tenant_id, email, google_sub, password_hash, full_name, role, "
            "is_active, approval_status, must_change_password, token_version, created_at, updated_at) "
            "VALUES (1, 'linked@venxr.test', 'google-sub', 'hash', 'Linked User', 'EMPLOYEE', "
            "1, 'APPROVED', 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
        )
    down = _alembic(["downgrade", "base"], url)
    assert down.returncode != 0
    assert "Google identity data would be lost" in down.stderr


def test_policy_pdf_migration_publishes_new_venxr_versions(tmp_path):
    database_path = tmp_path / "policy-pdfs.db"
    url = f"sqlite:///{database_path.as_posix()}"
    prior = _alembic(["upgrade", "d11a4d5c81b2"], url)
    assert prior.returncode == 0, prior.stderr

    policies = [
        ("Leave Policy (demo)", "Leave", "Employee_Leave_Policy_Venxr.pdf"),
        ("Work From Home Policy (demo)", "WFH", "WFH_Policy_Venxr.pdf"),
    ]
    with sqlite3.connect(database_path) as connection:
        tenant_id = connection.execute(
            "SELECT id FROM organizations WHERE slug = 'venxr'"
        ).fetchone()[0]
        for title, category, _ in policies:
            policy_id = connection.execute(
                "INSERT INTO policy_documents "
                "(tenant_id, title, category, description, created_at) "
                "VALUES (?, ?, ?, NULL, CURRENT_TIMESTAMP)",
                (tenant_id, title, category),
            ).lastrowid
            old_data = b"%PDF-1.4 old policy"
            file_id = connection.execute(
                "INSERT INTO stored_files "
                "(tenant_id, owner_id, filename, content_type, size_bytes, sha256, data, created_at) "
                "VALUES (?, NULL, 'old.pdf', 'application/pdf', ?, ?, ?, CURRENT_TIMESTAMP)",
                (tenant_id, len(old_data), "old", old_data),
            ).lastrowid
            connection.execute(
                "INSERT INTO policy_versions "
                "(tenant_id, policy_id, version_no, file_id, effective_date, change_note, "
                "uploaded_by_id, created_at) "
                "VALUES (?, ?, 1, ?, '2026-01-01', 'Initial version', NULL, CURRENT_TIMESTAMP)",
                (tenant_id, policy_id, file_id),
            )

    upgraded = _alembic(["upgrade", "head"], url)
    assert upgraded.returncode == 0, upgraded.stderr

    with sqlite3.connect(database_path) as connection:
        for title, category, filename in policies:
            current = connection.execute(
                "SELECT pv.version_no, sf.filename, sf.sha256, sf.data "
                "FROM policy_documents pd "
                "JOIN policy_versions pv ON pv.policy_id = pd.id "
                "JOIN stored_files sf ON sf.id = pv.file_id "
                "WHERE pd.title = ? AND pd.category = ? "
                "ORDER BY pv.version_no DESC LIMIT 1",
                (title, category),
            ).fetchone()
            expected_data = (BACKEND / "assets" / "policies" / filename).read_bytes()
            assert current[0] == 2
            assert current[1] == filename
            assert current[2] == hashlib.sha256(expected_data).hexdigest()
            assert current[3] == expected_data
