"""People, organisation, company configuration, notifications, audit log and stored files."""
from datetime import date, datetime

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, Date, Float, ForeignKey, Index, Integer,
    LargeBinary, String, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base, UTCDateTime, utcnow
from app.enums import Role
from app.models._common import TenantScoped, enum_col


class Organization(Base):
    """A tenant in the shared application database."""

    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email_domain: Mapped[str | None] = mapped_column(String(253), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class CompanySettings(TenantScoped, Base):
    """Company-wide configuration owned by one organization."""

    __tablename__ = "company_settings"
    __table_args__ = (
        UniqueConstraint("tenant_id", name="uq_company_settings_tenant"),
        CheckConstraint(
            "location_check_interval_hours BETWEEN 1 AND 8",
            name="ck_company_settings_location_interval",
        ),
        CheckConstraint(
            "presence_check_interval_minutes BETWEEN 2 AND 30",
            name="ck_company_settings_presence_interval",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_name: Mapped[str] = mapped_column(String(120), default="Company")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    # GPS fixes with a worse accuracy radius than this are rejected at check-in.
    max_gps_accuracy_m: Mapped[int] = mapped_column(Integer, default=150)
    # Comma-separated ISO weekday numbers treated as non-working (6=Sat, 7=Sun).
    weekend_days: Mapped[str] = mapped_column(String(20), default="6,7")
    location_check_interval_hours: Mapped[int] = mapped_column(Integer, default=2)
    # While the app is open during an office session, presence is sampled this often to
    # measure time spent outside the office.
    presence_check_interval_minutes: Mapped[int] = mapped_column(
        Integer, default=5, server_default=text("5"),
    )
    logo_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("stored_files.id", name="fk_company_settings_logo_file", ondelete="SET NULL"),
    )
    login_background_file_id: Mapped[int | None] = mapped_column(
        ForeignKey("stored_files.id", name="fk_company_settings_login_background_file", ondelete="SET NULL"),
    )
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class Department(TenantScoped, Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_department_tenant_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class User(TenantScoped, Base):
    """An employee account. Profile fields live here too (one row per person).

    The reporting line is an adjacency list: `manager_id` points at the direct manager.
    Multiple manager levels (Team Lead -> Dept Head -> Business Head) are simply a chain.
    """

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("manager_id IS NULL OR manager_id <> id", name="ck_users_not_own_manager"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[Role] = mapped_column(enum_col(Role), default=Role.EMPLOYEE)
    designation: Mapped[str | None] = mapped_column(String(120))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    manager_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    joining_date: Mapped[date | None] = mapped_column(Date)
    birth_date: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(String(30))
    photo_file_id: Mapped[int | None] = mapped_column(ForeignKey("stored_files.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    approval_status: Mapped[str] = mapped_column(
        String(20), default="APPROVED", server_default=text("'APPROVED'"), index=True,
    )
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    # Incremented on logout / password change to revoke previously issued tokens.
    token_version: Mapped[int] = mapped_column(Integer, default=0)
    location_consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    location_monitoring_consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # Version 3 covers periodic presence and Android foreground-service Wi-Fi monitoring.
    location_monitoring_consent_version: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    department: Mapped[Department | None] = relationship(lazy="joined")
    manager: Mapped["User | None"] = relationship(
        foreign_keys=[manager_id], remote_side=[id], lazy="select",
    )

    @property
    def is_admin(self) -> bool:
        return self.role in (Role.SUPER_ADMIN, Role.HR_ADMIN)


class Office(TenantScoped, Base):
    """An office geofence: either a circle (centre + radius) or a 4-corner polygon.

    For a polygon, latitude/longitude hold the centre of the corners (used for maps), and
    `boundary` holds the ordered corners as [[lat, lng], ...]. `boundary_buffer_m` widens the
    polygon to absorb indoor GPS drift.
    """

    __tablename__ = "offices"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_offices_lat"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_offices_lng"),
        CheckConstraint("radius_m >= 20 AND radius_m <= 5000", name="ck_offices_radius"),
        CheckConstraint("geofence_type IN ('CIRCLE', 'POLYGON')", name="ck_offices_geofence_type"),
        CheckConstraint("boundary_buffer_m BETWEEN 0 AND 200", name="ck_offices_boundary_buffer"),
        CheckConstraint("wifi_min_rssi BETWEEN -90 AND -30", name="ck_offices_wifi_min_rssi"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(String(255))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    radius_m: Mapped[int] = mapped_column(Integer)
    geofence_type: Mapped[str] = mapped_column(String(10), default="CIRCLE", server_default=text("'CIRCLE'"))
    boundary: Mapped[list | None] = mapped_column(JSON)
    boundary_buffer_m: Mapped[int] = mapped_column(Integer, default=20, server_default=text("20"))
    wifi_min_rssi: Mapped[int] = mapped_column(Integer, default=-70, server_default=text("-70"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    networks: Mapped[list["OfficeNetwork"]] = relationship(
        back_populates="office", cascade="all, delete-orphan", order_by="OfficeNetwork.id",
    )


class OfficeNetwork(TenantScoped, Base):
    """An HR-authorized Wi-Fi access point identified by its SSID and BSSID."""

    __tablename__ = "office_networks"
    __table_args__ = (
        UniqueConstraint("tenant_id", "bssid", name="uq_office_networks_tenant_bssid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    office_id: Mapped[int] = mapped_column(ForeignKey("offices.id", ondelete="CASCADE"), index=True)
    ssid: Mapped[str] = mapped_column(String(32))
    bssid: Mapped[str] = mapped_column(String(17))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    office: Mapped[Office] = relationship(back_populates="networks")


class Holiday(TenantScoped, Base):
    __tablename__ = "holidays"
    __table_args__ = (UniqueConstraint("tenant_id", "date", name="uq_holiday_tenant_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(120))


class Notification(TenantScoped, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "is_read"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(200))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class AuditLog(TenantScoped, Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

    actor: Mapped[User | None] = relationship(lazy="joined")


class MilestoneEmail(TenantScoped, Base):
    """Idempotent email queue entry for a birthday or work anniversary."""

    __tablename__ = "milestone_emails"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "event_type", "event_year", name="uq_milestone_email_event"),
        Index("ix_milestone_emails_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    event_type: Mapped[str] = mapped_column(String(24))
    event_year: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class StoredFile(TenantScoped, Base):
    """Uploaded file bytes kept in the database.

    Free hosting tiers have ephemeral disks, so receipts/policies/photos live in Postgres.
    Access is always checked by the endpoint that serves the file.
    """

    __tablename__ = "stored_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    # use_alter: users <-> stored_files reference each other, so this FK is added after both tables exist.
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL", use_alter=True, name="fk_stored_files_owner_id"))
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
