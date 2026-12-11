"""Password hashing (Argon2) and JWT access tokens."""
import secrets
import string
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings
from app.database import utcnow

_hasher = PasswordHasher()
JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def generate_temp_password(length: int = 10) -> str:
    """Readable temporary password (no look-alike characters). Must be changed on first login."""
    alphabet = "".join(c for c in string.ascii_letters + string.digits if c not in "0OoIl1")
    return "".join(secrets.choice(alphabet) for _ in range(length))


def create_access_token(user_id: int, token_version: int, tenant_id: int) -> str:
    settings = get_settings()
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "tid": tenant_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=settings.jwt_expire_hours)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def create_presence_monitor_token(user_id: int, token_version: int, tenant_id: int, session_id: int) -> tuple[str, datetime]:
    """Issue a short-lived token scoped to presence samples for one active attendance session."""
    now = utcnow()
    expires_at = now + timedelta(hours=18)
    payload = {
        "purpose": "office_wifi_monitor",
        "uid": user_id,
        "tv": token_version,
        "tid": tenant_id,
        "sid": session_id,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=JWT_ALGORITHM), expires_at


def decode_access_token(token: str) -> dict:
    """Raises jwt.PyJWTError if the token is invalid or expired."""
    return jwt.decode(token, get_settings().jwt_secret, algorithms=[JWT_ALGORITHM])
