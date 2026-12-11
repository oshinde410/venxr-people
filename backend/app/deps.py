"""FastAPI dependencies: database session, current user and role checks.

Every permission decision is made here or in services, from the database — never from
anything the client claims about itself.
"""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.enums import Role
from app.models import User
from app.security import decode_access_token

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


def get_user_allow_password_change(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Authenticated user, even if they still have to change their temporary password."""
    if credentials is None:
        raise _unauthorized()
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
        token_version = int(payload.get("tv", -1))
        tenant_id = int(payload["tid"]) if "tid" in payload else None
    except jwt.ExpiredSignatureError:
        raise _unauthorized("Session expired. Please log in again.")
    except (jwt.PyJWTError, KeyError, ValueError):
        raise _unauthorized("Invalid token")

    if tenant_id is None:
        db.info["allow_unscoped"] = True
        user = db.get(User, user_id)
        db.info.pop("allow_unscoped", None)
        if user is not None:
            db.info["tenant_id"] = user.tenant_id
    else:
        db.info["tenant_id"] = tenant_id
        user = db.get(User, user_id)
    if user is None or not user.is_active or user.token_version != token_version:
        raise _unauthorized("Session is no longer valid. Please log in again.")
    if tenant_id is not None and user.tenant_id != tenant_id:
        raise _unauthorized("Session is no longer valid. Please log in again.")
    return user


def get_current_user(user: User = Depends(get_user_allow_password_change)) -> User:
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "PASSWORD_CHANGE_REQUIRED")
    return user


def require_roles(*roles: Role):
    allowed = set(roles)

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action")
        return user

    return checker


require_admin = require_roles(Role.SUPER_ADMIN, Role.HR_ADMIN)
require_super_admin = require_roles(Role.SUPER_ADMIN)
require_manager_or_admin = require_roles(Role.SUPER_ADMIN, Role.HR_ADMIN, Role.MANAGER)
