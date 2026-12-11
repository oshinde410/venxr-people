"""SMTP email delivery and tenant-specific sender identity."""
import logging
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.enums import Role
from app.models import Organization, User

logger = logging.getLogger("venxr.email")


class EmailDeliveryError(RuntimeError):
    pass


def email_configured() -> bool:
    settings = get_settings()
    return bool(settings.smtp_host and settings.smtp_from_email)


def send_email(to: str, subject: str, body: str, *, reply_to: str | None = None,
               from_name: str | None = None) -> None:
    settings = get_settings()
    if not email_configured():
        raise EmailDeliveryError("Email delivery is not configured. Configure SMTP_HOST and SMTP_FROM_EMAIL.")

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = formataddr((from_name or settings.smtp_from_name, settings.smtp_from_email))
    message["To"] = to
    if reply_to:
        message["Reply-To"] = reply_to
    message.set_content(body)

    try:
        if settings.smtp_ssl:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                _authenticate(smtp, settings.smtp_username, settings.smtp_password)
                _send_message(smtp, message)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                smtp.ehlo()
                if settings.smtp_starttls:
                    smtp.starttls()
                    smtp.ehlo()
                _authenticate(smtp, settings.smtp_username, settings.smtp_password)
                _send_message(smtp, message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.exception("SMTP delivery failed")
        raise EmailDeliveryError("SMTP delivery failed. Check the mail server configuration.") from exc


def _authenticate(smtp: smtplib.SMTP | smtplib.SMTP_SSL, username: str, password: str) -> None:
    if username:
        smtp.login(username, password)


def _send_message(smtp: smtplib.SMTP | smtplib.SMTP_SSL, message: EmailMessage) -> None:
    refused = smtp.send_message(message)
    if refused:
        raise smtplib.SMTPRecipientsRefused(refused)


def tenant_email_identity(db: Session, recipient: User) -> tuple[str | None, str]:
    """Return a company admin Reply-To and tenant-specific display sender."""
    org = db.get(Organization, recipient.tenant_id)
    preferred = Role.SUPER_ADMIN if recipient.role == Role.HR_ADMIN else Role.HR_ADMIN
    admin = db.scalar(
        select(User).where(
            User.role == preferred,
            User.is_active.is_(True),
            User.id != recipient.id,
        ).order_by(User.id)
    )
    if admin is None:
        admin = db.scalar(
            select(User).where(
                User.role.in_([Role.HR_ADMIN, Role.SUPER_ADMIN]),
                User.is_active.is_(True),
                User.id != recipient.id,
            ).order_by(User.id)
        )
    company = org.name if org else "Your company"
    sender_role = "Super-admin" if recipient.role == Role.HR_ADMIN else "HR"
    return (admin.email if admin else None, f"{company} {sender_role}")


def send_employee_credentials(db: Session, recipient: User, password: str) -> None:
    reply_to, sender_name = tenant_email_identity(db, recipient)
    company = db.get(Organization, recipient.tenant_id)
    company_name = company.name if company else "your company"
    send_email(
        recipient.email,
        f"Your {company_name} Venxr People account",
        (
            f"Hello {recipient.full_name},\n\n"
            f"Your Venxr People account for {company_name} is ready.\n"
            f"Sign in with this email address: {recipient.email}\n"
            f"Temporary password: {password}\n\n"
            "You will be asked to change this password after signing in.\n"
        ),
        reply_to=reply_to,
        from_name=sender_name,
    )
