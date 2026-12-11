import re
import secrets
from datetime import date
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db, utcnow
from app.deps import get_current_user, get_user_allow_password_change, require_admin
from app.enums import Role
from app.models import CompanySettings, Organization, User
from app.schemas.auth import (
    ChangePasswordIn, GoogleAuthResult, GoogleCredentialIn, LoginIn, RegisterCompanyIn,
    RegistrationOut, RegisterIn, RejectRegistrationIn, TokenOut,
)
from app.schemas.common import Message, UserOut
from app.security import create_access_token, hash_password, verify_password
from app.services.files import IMAGE_TYPES, save_upload
from app.services.notify import audit, notify_approvers
from app.services.organizations import VENXR_EMAIL_DOMAINS, organization_for_email
from app.services.ratelimit import login_limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Verifying against a dummy hash keeps response time similar for unknown emails.
_DUMMY_HASH = hash_password("not-a-real-password")
CONSUMER_EMAIL_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com"}


def _lookup_user_by_email(db: Session, email: str) -> User | None:
    was_unscoped = db.info.get("allow_unscoped", False)
    tenant_id = db.info.pop("tenant_id", None)
    db.info["allow_unscoped"] = True
    try:
        return db.scalar(select(User).where(func.lower(User.email) == email.lower()))
    finally:
        if tenant_id is not None:
            db.info["tenant_id"] = tenant_id
        if not was_unscoped:
            db.info.pop("allow_unscoped", None)


def _organization_for_email(db: Session, email: str) -> Organization | None:
    return organization_for_email(db, email)


def _create_access_result(user: User) -> TokenOut:
    return TokenOut(
        access_token=create_access_token(user.id, user.token_version, user.tenant_id),
        user=UserOut.of(user),
    )


def _pending_result() -> GoogleAuthResult:
    return GoogleAuthResult(
        pending_approval=True,
        message="Your registration is awaiting approval from your company's HR or Super-admin.",
    )


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = body.email.lower()
    client_ip = request.client.host if request.client else "unknown"
    if not login_limiter.hit(f"{client_ip}:{email}"):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many login attempts. Try again in a few minutes.")

    user = _lookup_user_by_email(db, email)
    if user is None:
        verify_password(body.password, _DUMMY_HASH)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    db.info["tenant_id"] = user.tenant_id
    if not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    login_limiter.reset(f"{client_ip}:{email}")
    if user.approval_status == "PENDING":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your registration is awaiting company approval.")
    if user.approval_status == "REJECTED":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your registration was not approved. Contact your company's HR.")
    organization = db.get(Organization, user.tenant_id)
    if not user.is_active or organization is None or not organization.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated. Contact HR.")

    return _create_access_result(user)


async def _submit_public_registration(
    body: RegisterIn, db: Session, profile_image: UploadFile | None = None,
):
    email = str(body.email).lower()
    organization = _organization_for_email(db, email)
    if organization is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No active organization uses this email domain. Check the address or register your company.",
        )

    existing = _lookup_user_by_email(db, email)
    if existing is not None:
        if existing.tenant_id != organization.id or existing.approval_status != "REJECTED":
            raise HTTPException(status.HTTP_409_CONFLICT, "An account or registration already exists for this email.")
        existing.full_name = body.full_name.strip()
        existing.role = body.requested_role
        existing.password_hash = hash_password(body.password)
        existing.is_active = False
        existing.approval_status = "PENDING"
        existing.approved_by_id = None
        existing.approved_at = None
        existing.rejection_reason = None
        if "birth_date" in body.model_fields_set:
            existing.birth_date = body.birth_date
        if "phone" in body.model_fields_set:
            existing.phone = body.phone.strip() if body.phone else None
        existing.token_version += 1
        user = existing
    else:
        user = User(
            tenant_id=organization.id,
            email=email,
            full_name=body.full_name.strip(),
            role=body.requested_role,
            password_hash=hash_password(body.password),
            birth_date=body.birth_date,
            phone=body.phone.strip() if body.phone else None,
            must_change_password=False,
            is_active=False,
            approval_status="PENDING",
        )
        db.add(user)

    db.info["tenant_id"] = organization.id
    db.flush()
    if profile_image is not None:
        image = await save_upload(
            db, profile_image, user, IMAGE_TYPES - {"image/heic", "image/heif"},
            get_settings().max_photo_bytes,
        )
        user.photo_file_id = image.id
    notify_approvers(
        db, user, "Registration approval needed", f"{user.full_name} requested access.",
        "/admin/employees?registrations",
    )
    db.commit()
    return Message(message="Registration submitted. HR or the Super-admin must approve your account.")


@router.post("/register", response_model=Message, status_code=202)
async def register(body: RegisterIn, db: Session = Depends(get_db)):
    return await _submit_public_registration(body, db)


@router.post("/register-with-profile", response_model=Message, status_code=202)
async def register_with_profile(
    email: str = Form(...), full_name: str = Form(...), password: str = Form(...),
    requested_role: Role = Form(default=Role.EMPLOYEE), birth_date: date | None = Form(default=None),
    phone: str | None = Form(default=None, max_length=30),
    profile_image: UploadFile | None = File(default=None), db: Session = Depends(get_db),
):
    try:
        body = RegisterIn(
            email=email, full_name=full_name, password=password, requested_role=requested_role,
            birth_date=birth_date, phone=phone or None,
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors(include_url=False)) from exc
    return await _submit_public_registration(body, db, profile_image)


@router.post("/register-company", response_model=TokenOut, status_code=201)
def register_company(body: RegisterCompanyIn, db: Session = Depends(get_db)):
    email = str(body.email).lower()
    domain = email.rsplit("@", 1)[-1]
    if domain in CONSUMER_EMAIL_DOMAINS or domain == "example.com":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Use your organization's work email domain to create a company account.",
        )
    existing_org = db.scalar(select(Organization).where(
        func.lower(Organization.email_domain) == domain,
    ))
    if domain in VENXR_EMAIL_DOMAINS or existing_org is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This email domain already belongs to an organization.")
    if _lookup_user_by_email(db, email) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account already exists for this email.")

    base_slug = re.sub(r"[^a-z0-9]+", "-", body.company_name.lower()).strip("-")[:60] or "company"
    slug = base_slug
    if db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        slug = f"{base_slug}-{secrets.token_hex(3)}"
    organization = Organization(
        name=body.company_name.strip(), slug=slug, email_domain=domain, is_active=True,
    )
    db.add(organization)
    try:
        db.flush()
        db.info["tenant_id"] = organization.id
        settings = CompanySettings(tenant_id=organization.id, company_name=organization.name)
        db.add(settings)
        db.flush()
        user = User(
            tenant_id=organization.id,
            email=email,
            full_name=body.full_name.strip(),
            role=Role.SUPER_ADMIN,
            password_hash=hash_password(body.password),
            must_change_password=False,
            is_active=True,
            approval_status="APPROVED",
        )
        db.add(user)
        from scripts._common import ensure_defaults
        ensure_defaults(db)
        db.flush()
        audit(db, user, "organization.created", "organization", organization.id,
              {"name": organization.name, "email_domain": domain})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Company domain or email is already registered.") from exc

    return _create_access_result(user)


@router.get("/registrations/pending", response_model=list[RegistrationOut])
def pending_registrations(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    pending = db.scalars(
        select(User).where(User.approval_status == "PENDING").order_by(User.created_at)
    )
    return [
        RegistrationOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            requested_role=user.role,
            created_at=user.created_at.isoformat(),
            birth_date=user.birth_date,
            phone=user.phone,
            has_photo=user.photo_file_id is not None,
        )
        for user in pending
    ]


@router.post("/registrations/{user_id}/approve", response_model=Message)
def approve_registration(
    user_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None or user.approval_status != "PENDING":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending registration not found")
    if user.id == actor.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot approve your own registration.")
    if user.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a Super-admin can approve a Super-admin account.")

    user.approval_status = "APPROVED"
    user.approved_by_id = actor.id
    user.approved_at = utcnow()
    user.is_active = True
    user.rejection_reason = None
    audit(db, actor, "registration.approved", "user", user.id, {"role": user.role.value})
    db.commit()
    return Message(message=f"Registration approved for {user.email}.")


@router.post("/registrations/{user_id}/reject", response_model=Message)
def reject_registration(
    user_id: int, body: RejectRegistrationIn, actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None or user.approval_status != "PENDING":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Pending registration not found")
    if user.id == actor.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You cannot reject your own registration.")
    if user.role == Role.SUPER_ADMIN and actor.role != Role.SUPER_ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a Super-admin can reject a Super-admin account.")

    user.approval_status = "REJECTED"
    user.rejection_reason = body.reason.strip()
    user.is_active = False
    user.token_version += 1
    audit(db, actor, "registration.rejected", "user", user.id, {"reason": body.reason.strip()})
    db.commit()
    return Message(message=f"Registration rejected for {user.email}.")


@router.get("/google/config")
def google_config():
    client_id = get_settings().google_client_id.strip()
    return {"client_id": client_id or None}


@router.post("/google", response_model=GoogleAuthResult)
def google_login(body: GoogleCredentialIn, db: Session = Depends(get_db)):
    client_id = get_settings().google_client_id.strip()
    if not client_id:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google sign-in is not configured.")
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token
    try:
        claims = id_token.verify_oauth2_token(body.credential, google_requests.Request(), client_id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google credential is invalid or expired.") from exc

    email = claims.get("email")
    subject = claims.get("sub")
    if not isinstance(email, str) or not claims.get("email_verified") or not isinstance(subject, str):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Google did not verify this email address.")
    email = email.lower()
    user = _lookup_user_by_email(db, email)
    if user is not None:
        db.info["tenant_id"] = user.tenant_id
        organization = db.get(Organization, user.tenant_id)
        if organization is None or not organization.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This organization is inactive.")
        if user.google_sub and user.google_sub != subject:
            raise HTTPException(status.HTTP_409_CONFLICT, "This account is linked to a different Google identity.")
        if user.google_sub is None:
            user.google_sub = subject
            db.commit()
        if user.approval_status == "PENDING":
            return _pending_result()
        if user.approval_status == "REJECTED" or not user.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is not approved. Contact your company's HR.")
        token = _create_access_result(user)
        return GoogleAuthResult(
            pending_approval=False, access_token=token.access_token, user=token.user,
            message="Signed in with Google.",
        )

    organization = _organization_for_email(db, email)
    if organization is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No organization uses this email domain. Register your company or use a company work email.",
        )
    random_password = secrets.token_urlsafe(32)
    user = User(
        tenant_id=organization.id,
        email=email,
        full_name=str(claims.get("name") or email.split("@", 1)[0])[:120],
        role=Role.EMPLOYEE,
        password_hash=hash_password(random_password),
        google_sub=subject,
        must_change_password=False,
        is_active=False,
        approval_status="PENDING",
    )
    db.info["tenant_id"] = organization.id
    db.add(user)
    try:
        db.flush()
        notify_approvers(
            db, user, "Registration approval needed", f"{user.full_name} requested access.",
            "/admin/employees?registrations",
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account already exists for this Google email.") from exc
    return _pending_result()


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
    return _create_access_result(user)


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
    user.location_monitoring_consent_at = None
    user.auto_attendance_consent_at = None
    audit(db, user, "attendance.location_consent_withdrawn", "user", user.id)
    db.commit()
    return UserOut.of(user)


@router.post("/auto-attendance-consent", response_model=UserOut)
def give_auto_attendance_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = utcnow()
    if user.location_consent_at is None:
        user.location_consent_at = now
        audit(db, user, "attendance.location_consent", "user", user.id)
    if user.auto_attendance_consent_at is None:
        user.auto_attendance_consent_at = now
        audit(db, user, "attendance.auto_geofence_consent", "user", user.id)
    db.commit()
    return UserOut.of(user)


@router.delete("/auto-attendance-consent", response_model=UserOut)
def withdraw_auto_attendance_consent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.auto_attendance_consent_at = None
    user.suppress_auto_checkin_until_exit = False
    audit(db, user, "attendance.auto_geofence_consent_withdrawn", "user", user.id)
    db.commit()
    return UserOut.of(user)


@router.post("/location-monitoring-consent", response_model=UserOut)
def give_location_monitoring_consent(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.location_consent_at is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Give attendance location consent before enabling scheduled location checks.",
        )
    if user.location_monitoring_consent_at is None:
        user.location_monitoring_consent_at = utcnow()
        audit(db, user, "attendance.location_monitoring_consent", "user", user.id)
        db.commit()
    return UserOut.of(user)


@router.delete("/location-monitoring-consent", response_model=UserOut)
def withdraw_location_monitoring_consent(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    user.location_monitoring_consent_at = None
    audit(db, user, "attendance.location_monitoring_consent_withdrawn", "user", user.id)
    db.commit()
    return UserOut.of(user)
