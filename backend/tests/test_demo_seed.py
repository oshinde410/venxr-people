import pytest

from app.config import Settings
from app.enums import Role
from app.models import User
from scripts.seed_demo import DEMO_PASSWORD, PEOPLE, demo_password, demo_seed_exists


def test_production_demo_seed_requires_explicit_opt_in():
    with pytest.raises(SystemExit, match="DEMO_MODE=true"):
        demo_password(Settings(environment="production", jwt_secret="x" * 32))


def test_production_demo_seed_requires_configured_password():
    with pytest.raises(SystemExit, match="DEMO_PASSWORD"):
        demo_password(Settings(environment="production", demo_mode=True, jwt_secret="x" * 32))


def test_local_demo_password_keeps_existing_default():
    assert demo_password(Settings()) == DEMO_PASSWORD


def test_demo_seed_only_skips_when_all_demo_accounts_exist(db):
    for key, name, role, *_ in PEOPLE:
        db.add(User(
            email=f"{key.replace('_', '.')}@example.com",
            full_name=name,
            role=role,
            password_hash="unused",
        ))
    db.commit()
    assert demo_seed_exists(db)


def test_demo_seed_refuses_a_non_empty_database(db, make_user):
    make_user(Role.EMPLOYEE)
    with pytest.raises(SystemExit, match="non-empty database"):
        demo_seed_exists(db)
