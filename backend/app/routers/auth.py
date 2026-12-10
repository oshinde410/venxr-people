from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db, utcnow
from app.deps import get_current_user, get_user_allow_password_change
from app.models import User
from app.schemas.auth import ChangePasswordIn, LoginIn, TokenOut
from app.schemas.common import Message, UserOut
from app.security import create_access_token, hash_password, verify_password
from app.services.notify import audit
from app.services.ratelimit import login_limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Verifying against a dummy hash keeps response time similar for unknown emails.
_DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    client_ip = request.client.host if request.client else "unknown"
    if not login_limiter.hit(f"{client_ip}:{email}"):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Try again in a few minutes.")

    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if user is None:
        verify_password(body.password, _DUMMY_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated. Contact HR.")

    login_limiter.reset(f"{client_ip}:{email}")
    return TokenOut(access_token=create_access_token(user.id, user.token_version), user=UserOut.of(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_user_allow_password_change)):
    return UserOut.of(user)


@router.post("/change-password", response_model=TokenOut)
def change_password(body: ChangePasswordIn, user: User = Depends(get_user_allow_password_change),
                    db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if body.new_password == body.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Choose a password different from the current one")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.token_version += 1  # signs out other devices
    audit(db, user, "auth.password_changed", "user", user.id)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.token_version), user=UserOut.of(user))


@router.post("/logout", response_model=Message)
def logout(user: User = Depends(get_user_allow_password_change), db: Session = Depends(get_db)):
    """Revokes every token issued to this user so far (all devices)."""
    user.token_version += 1
    db.commit()
    return Message(message="Logged out")


@router.post("/location-consent", response_model=UserOut)
def give_location_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.location_consent_at is None:
        user.location_consent_at = utcnow()
        audit(db, user, "attendance.location_consent", "user", user.id)
        db.commit()
    return UserOut.of(user)


@router.delete("/location-consent", response_model=UserOut)
def withdraw_location_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.location_consent_at = None
    audit(db, user, "attendance.location_consent_withdrawn", "user", user.id)
    db.commit()
    return UserOut.of(user)
