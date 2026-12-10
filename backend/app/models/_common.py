from sqlalchemy import Enum


def enum_col(enum_cls):
    """Store enums as plain strings (portable across SQLite and PostgreSQL)."""
    return Enum(enum_cls, native_enum=False, length=20, validate_strings=True)
