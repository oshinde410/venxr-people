"""Test fixtures: a fresh in-memory database per test, a frozen clock and user factories."""
import os
from datetime import date, datetime, timezone

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-that-is-at-least-32-bytes-long"
os.environ["ALLOWED_EMAIL_DOMAIN"] = ""
os.environ["CORS_ORIGINS"] = ""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (register tables)
from app.database import Base, get_db
from app.enums import Role
from app.main import app
from app.models import Department, LeaveType, Office, Organization, User
import app.security as security
from argon2 import PasswordHasher
from app.security import create_access_token, hash_password

# Production uses strong Argon2 parameters; tests use cheap ones so the suite runs fast.
security._hasher = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)
from app.services import clock
from app.services.ratelimit import login_limiter

# Pune, roughly. Test-only coordinates.
OFFICE_LAT, OFFICE_LNG = 18.5204, 73.8567
METRES_PER_DEGREE_LAT = 111_195.08


def north_of_office(metres: float) -> tuple[float, float]:
    return OFFICE_LAT + metres / METRES_PER_DEGREE_LAT, OFFICE_LNG


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")


def _make_test_engine():
    """In-memory SQLite by default; set TEST_DATABASE_URL to run the suite against PostgreSQL."""
    if TEST_DATABASE_URL:
        from sqlalchemy import text
        from app.database import make_engine
        engine = make_engine(TEST_DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1))
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE; CREATE SCHEMA public"))
        return engine
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    return engine


@pytest.fixture
def db():
    engine = _make_test_engine()
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSession()
    session.info["tenant_id"] = 1
    session.add(Organization(
        id=1, name="Venxr Test", slug="venxr-test", email_domain="venxr-test.com", is_active=True,
    ))
    session.commit()

    def _get_db():
        s = TestingSession()
        s.info["tenant_id"] = 1
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db
    login_limiter._hits.clear()
    yield session
    session.close()
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def client(db):
    return TestClient(app)


class FrozenClock:
    def __init__(self):
        # Wednesday 10 Dec 2025, 10:00 IST = 04:30 UTC
        self.now = datetime(2025, 12, 10, 4, 30, tzinfo=timezone.utc)

    def set(self, value: datetime):
        self.now = value

    def advance(self, **kwargs):
        from datetime import timedelta
        self.now += timedelta(**kwargs)


@pytest.fixture
def frozen(monkeypatch):
    fc = FrozenClock()
    monkeypatch.setattr(clock, "now_utc", lambda: fc.now)
    return fc


@pytest.fixture
def make_user(db):
    counter = {"n": 0}

    def _make(role: Role = Role.EMPLOYEE, manager: User | None = None, name: str | None = None,
              department: Department | None = None, password: str = "password123") -> User:
        counter["n"] += 1
        user = User(
            email=f"user{counter['n']}@venxr-test.com", full_name=name or f"User {counter['n']}", role=role,
            password_hash=hash_password(password), must_change_password=False,
            manager_id=manager.id if manager else None, department_id=department.id if department else None,
            joining_date=date(2024, 1, 1),
        )
        db.add(user)
        db.commit()
        return user

    return _make


def auth(user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(user.id, user.token_version, user.tenant_id)}"}


@pytest.fixture
def office(db):
    o = Office(name="Pune HQ", latitude=OFFICE_LAT, longitude=OFFICE_LNG, radius_m=100, is_active=True)
    db.add(o)
    db.commit()
    return o


@pytest.fixture
def leave_types(db):
    types = [LeaveType(code="CL", name="Casual Leave", annual_quota=8),
             LeaveType(code="SL", name="Sick Leave", annual_quota=6),
             LeaveType(code="EL", name="Earned Leave", annual_quota=12, allow_half_day=False)]
    db.add_all(types)
    db.commit()
    return {t.code: t for t in types}


@pytest.fixture
def org(make_user):
    """Super-admin, HR, a 2-level management chain and two employees, plus an outsider team."""
    superadmin = make_user(Role.SUPER_ADMIN, name="Sam Super")
    hr = make_user(Role.HR_ADMIN, name="Hana HR")
    head = make_user(Role.MANAGER, name="Dev Head")
    lead = make_user(Role.MANAGER, manager=head, name="Lee Lead")
    emp = make_user(Role.EMPLOYEE, manager=lead, name="Eve Employee")
    emp2 = make_user(Role.EMPLOYEE, manager=lead, name="Eli Employee")
    other_mgr = make_user(Role.MANAGER, name="Ola Other")
    outsider = make_user(Role.EMPLOYEE, manager=other_mgr, name="Out Sider")
    return dict(superadmin=superadmin, hr=hr, head=head, lead=lead, emp=emp, emp2=emp2,
                other_mgr=other_mgr, outsider=outsider)
