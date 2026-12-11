"""Database engine, session factory and shared column types."""
from datetime import datetime, timezone

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker, with_loader_criteria
from sqlalchemy.types import TypeDecorator

from app.config import get_settings


class Base(DeclarativeBase):
    pass


class UTCDateTime(TypeDecorator):
    """Stores timezone-aware datetimes as UTC and always returns aware UTC values.

    PostgreSQL keeps the timezone natively; SQLite does not, so we normalise both ways.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Naive datetimes are not allowed; use timezone-aware UTC")
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def make_engine(url: str):
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_conn, _record):  # SQLite ignores FKs unless asked
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


@event.listens_for(Session, "do_orm_execute")
def _scope_tenant_queries(execute_state):
    session = execute_state.session
    tenant_id = session.info.get("tenant_id")
    scoped_mappers = [
        mapper for mapper in execute_state.all_mappers
        if getattr(mapper.class_, "__tenant_scoped__", False)
    ]
    if tenant_id is None:
        if scoped_mappers and not session.info.get("allow_unscoped"):
            raise RuntimeError("Tenant context is required for company data")
        return
    for mapper in scoped_mappers:
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                mapper.class_, lambda model: model.tenant_id == tenant_id, include_aliases=True,
            )
        )


@event.listens_for(Session, "before_flush")
def _set_and_validate_tenant(session, _flush_context, _instances):
    tenant_id = session.info.get("tenant_id")
    for instance in session.new.union(session.dirty):
        if not getattr(type(instance), "__tenant_scoped__", False):
            continue
        if instance.tenant_id is None:
            if tenant_id is None:
                raise RuntimeError("Tenant context is required to save company data")
            instance.tenant_id = tenant_id
        elif tenant_id is not None and instance.tenant_id != tenant_id:
            raise RuntimeError("Cannot write company data for another tenant")


engine = make_engine(get_settings().effective_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
