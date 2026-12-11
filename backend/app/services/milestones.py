"""Tenant-local birthday and work-anniversary reminder delivery."""
import logging
from datetime import date, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal, utcnow
from app.models import MilestoneEmail, Organization, User
from app.services import clock
from app.services.email import EmailDeliveryError, send_email, tenant_email_identity

logger = logging.getLogger("venxr.milestones")
MAX_ATTEMPTS = 5


def _event_matches(user: User, event_type: str, today: date) -> bool:
    return _event_matches_dates(user.birth_date, user.joining_date, event_type, today)


def _event_matches_dates(
    birth_date: date | None, joining_date: date | None, event_type: str, today: date,
) -> bool:
    if event_type == "BIRTHDAY":
        return bool(birth_date and (birth_date.month, birth_date.day) == (today.month, today.day))
    return bool(
        joining_date
        and joining_date.year < today.year
        and (joining_date.month, joining_date.day) == (today.month, today.day)
    )


def _queue_today(db: Session, today: date) -> None:
    users = db.scalars(
        select(User).where(
            User.is_active.is_(True),
            User.approval_status == "APPROVED",
        )
    )
    for user in users:
        for event_type in ("BIRTHDAY", "WORK_ANNIVERSARY"):
            if not _event_matches(user, event_type, today):
                continue
            exists = db.scalar(
                select(MilestoneEmail.id).where(
                    MilestoneEmail.user_id == user.id,
                    MilestoneEmail.event_type == event_type,
                    MilestoneEmail.event_year == today.year,
                )
            )
            if exists is not None:
                continue
            try:
                with db.begin_nested():
                    db.add(MilestoneEmail(
                        user_id=user.id,
                        event_type=event_type,
                        event_year=today.year,
                    ))
                    db.flush()
            except IntegrityError:
                # Another application worker queued the same tenant/user/year event.
                continue
    db.commit()


def _send_milestone(db: Session, entry: MilestoneEmail, user: User) -> None:
    reply_to, sender_name = tenant_email_identity(db, user)
    if entry.event_type == "BIRTHDAY":
        subject = f"Happy birthday, {user.full_name}!"
        body = (
            f"Hello {user.full_name},\n\n"
            "Wishing you a very happy birthday and a wonderful year ahead!\n\n"
            "Warm wishes,\nYour colleagues\n"
        )
    else:
        years = entry.event_year - user.joining_date.year
        subject = f"Congratulations on {years} year{'s' if years != 1 else ''} at the company"
        body = (
            f"Hello {user.full_name},\n\n"
            f"Congratulations on reaching {years} year{'s' if years != 1 else ''} with the company. "
            "Thank you for everything you bring to the team!\n\n"
            "Warm wishes,\nYour colleagues\n"
        )
    send_email(user.email, subject, body, reply_to=reply_to, from_name=sender_name)


def _process_tenant(tenant_id: int) -> None:
    with SessionLocal() as db:
        db.info["tenant_id"] = tenant_id
        tz = clock.company_tz(db)
        local_now = clock.now_utc().astimezone(tz)
        today = local_now.date()

        # Send on the event's local calendar day, starting at 09:00 company time.
        if local_now.hour >= 9:
            _queue_today(db, today)

        # Only retry this tenant's events on their local event day.
        candidates = db.execute(
            select(
                MilestoneEmail.id,
                MilestoneEmail.event_type,
                User.birth_date,
                User.joining_date,
            )
            .join(User, User.id == MilestoneEmail.user_id)
            .where(
                MilestoneEmail.event_year == today.year,
                MilestoneEmail.attempts < MAX_ATTEMPTS,
                MilestoneEmail.status.in_(["PENDING", "SENDING"]),
                User.is_active.is_(True),
                User.approval_status == "APPROVED",
            )
            .order_by(MilestoneEmail.id)
        )
        candidate_ids = [
            row.id for row in candidates
            if _event_matches_dates(row.birth_date, row.joining_date, row.event_type, today)
        ]

    for entry_id in candidate_ids:
        with SessionLocal() as db:
            db.info["tenant_id"] = tenant_id
            claimed_at = utcnow()
            claim = db.execute(
                update(MilestoneEmail)
                .where(
                    MilestoneEmail.id == entry_id,
                    MilestoneEmail.attempts < MAX_ATTEMPTS,
                    or_(
                        MilestoneEmail.status == "PENDING",
                        and_(
                            MilestoneEmail.status == "SENDING",
                            MilestoneEmail.updated_at <= claimed_at - timedelta(minutes=20),
                        ),
                    ),
                )
                .values(
                    status="SENDING",
                    attempts=MilestoneEmail.attempts + 1,
                    updated_at=claimed_at,
                )
            )
            if claim.rowcount != 1:
                db.rollback()
                continue
            db.commit()
            entry = db.get(MilestoneEmail, entry_id)
            if entry is None:
                raise RuntimeError(f"Claimed milestone email {entry_id} disappeared")
            user = db.get(User, entry.user_id)
            if user is None or not user.is_active or not _event_matches(user, entry.event_type, today):
                entry.status = "CANCELLED"
                entry.last_error = "The employee is inactive or the milestone date changed."
                entry.updated_at = utcnow()
                db.commit()
                continue

            try:
                _send_milestone(db, entry, user)
            except EmailDeliveryError as exc:
                entry.status = "FAILED" if entry.attempts >= MAX_ATTEMPTS else "PENDING"
                entry.last_error = str(exc)
                entry.updated_at = utcnow()
                db.commit()
                logger.warning(
                    "Milestone email %s for tenant %s failed (attempt %s/%s): %s",
                    entry.id, tenant_id, entry.attempts, MAX_ATTEMPTS, exc,
                )
            else:
                entry.status = "SENT"
                entry.last_error = None
                entry.sent_at = utcnow()
                entry.updated_at = utcnow()
                db.commit()


def process_milestone_emails() -> None:
    """Queue and deliver today's local-date milestones for each active organization."""
    with SessionLocal() as db:
        db.info["allow_unscoped"] = True
        tenant_ids = list(db.scalars(
            select(Organization.id).where(Organization.is_active.is_(True)).order_by(Organization.id)
        ))
    for tenant_id in tenant_ids:
        _process_tenant(tenant_id)
