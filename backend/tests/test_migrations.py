"""The Alembic migration must build exactly the schema the models describe."""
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
