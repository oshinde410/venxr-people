"""Company configuration: office geofences, settings, holidays and the audit log."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, require_admin, require_super_admin
from app.models import AuditLog, CompanySettings, Holiday, Office, OfficeNetwork, Organization, StoredFile, User
from app.schemas.admin import (
    CompanySettingsIO, HolidayIn, HolidayOut, LocationMonitoringIn, OfficeGeofenceOut,
    OfficeIn, OfficeNetworkIn, OfficeNetworkOut, OfficeOut, OfficeWifiSettingsIn,
)
from app.schemas.common import Message
from app.services.files import IMAGE_TYPES, file_response, save_upload
from app.services.notify import audit
from app.services.organizations import (
    VENXR_EMAIL_DOMAIN, VENXR_ORGANIZATION_SLUG, organization_for_email_domain,
)
from app.services.settings import get_company_settings

router = APIRouter(prefix="/api", tags=["admin"])


class BrandingOut(BaseModel):
    company_name: str | None = None
    logo_url: str | None = None
    login_background_url: str | None = None


def _branding_file_id(settings: CompanySettings, asset: Literal["logo", "login-background"]) -> int | None:
    return settings.logo_file_id if asset == "logo" else settings.login_background_file_id


def _branding_url(organization: Organization, file_id: int | None, asset: str) -> str | None:
    if file_id is None:
        return None
    return f"/api/branding/assets/{organization.slug}/{asset}?v={file_id}"


def _branding_out(db: Session, organization: Organization, settings: CompanySettings | None) -> BrandingOut:
    if settings is None:
        return BrandingOut(company_name=organization.name)
    logo = db.get(StoredFile, settings.logo_file_id) if settings.logo_file_id else None
    background = db.get(StoredFile, settings.login_background_file_id) if settings.login_background_file_id else None
    return BrandingOut(
        company_name=settings.company_name,
        logo_url=_branding_url(organization, logo.id, "logo")
        if logo is not None and logo.tenant_id == organization.id else None,
        login_background_url=_branding_url(organization, background.id, "login-background")
        if background is not None and background.tenant_id == organization.id else None,
    )


# ---------- Public company branding ----------

@router.get("/branding", response_model=BrandingOut)
def public_branding(email_domain: str = Query(default="", max_length=253), db: Session = Depends(get_db)):
    """Return only public branding for the active organization matching an email domain."""
    domain = email_domain.strip().lower().rstrip(".")
    organization = organization_for_email_domain(db, domain) if domain else None
    if organization is None:
        return BrandingOut()
    db.info["tenant_id"] = organization.id
    settings = db.scalar(select(CompanySettings).where(CompanySettings.tenant_id == organization.id))
    return _branding_out(db, organization, settings)


@router.get("/branding/assets/{slug}/{asset}")
def public_branding_asset(slug: str, asset: Literal["logo", "login-background"], db: Session = Depends(get_db)):
    organization = db.scalar(select(Organization).where(
        Organization.slug == slug,
        Organization.is_active.is_(True),
    ))
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Branding asset not found")
    db.info["tenant_id"] = organization.id
    settings = db.scalar(select(CompanySettings).where(CompanySettings.tenant_id == organization.id))
    file_id = _branding_file_id(settings, asset) if settings else None
    stored = db.get(StoredFile, file_id) if file_id else None
    if stored is None or stored.tenant_id != organization.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Branding asset not found")
    return file_response(stored)


# ---------- Company branding administration ----------

@router.get("/settings/branding", response_model=BrandingOut)
def read_branding(actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    organization = db.get(Organization, actor.tenant_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    return _branding_out(db, organization, get_company_settings(db))


@router.post("/settings/branding/{asset}", response_model=BrandingOut)
async def upload_branding(
    asset: Literal["logo", "login-background"],
    file: UploadFile = File(...),
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    allowed_image_types = IMAGE_TYPES - {"image/heic", "image/heif"}
    stored = await save_upload(db, file, actor, allowed_image_types, get_settings().max_photo_bytes)
    settings = get_company_settings(db)
    old_file_id = _branding_file_id(settings, asset)
    if asset == "logo":
        settings.logo_file_id = stored.id
    else:
        settings.login_background_file_id = stored.id
    db.flush()
    old_file = db.get(StoredFile, old_file_id) if old_file_id else None
    if old_file is not None and old_file.tenant_id == actor.tenant_id:
        db.delete(old_file)
    audit(db, actor, f"settings.branding_{asset.replace('-', '_')}_updated",
          "stored_file", stored.id, {"previous_file_id": old_file_id})
    db.commit()
    organization = db.get(Organization, actor.tenant_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    return _branding_out(db, organization, settings)


@router.delete("/settings/branding/{asset}", response_model=BrandingOut)
def delete_branding(
    asset: Literal["logo", "login-background"],
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    settings = get_company_settings(db)
    old_file_id = _branding_file_id(settings, asset)
    if asset == "logo":
        settings.logo_file_id = None
    else:
        settings.login_background_file_id = None
    db.flush()
    old_file = db.get(StoredFile, old_file_id) if old_file_id else None
    if old_file is not None and old_file.tenant_id == actor.tenant_id:
        db.delete(old_file)
    audit(db, actor, f"settings.branding_{asset.replace('-', '_')}_removed",
          "stored_file", old_file_id)
    db.commit()
    organization = db.get(Organization, actor.tenant_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    return _branding_out(db, organization, settings)


# ---------- Offices and geofences ----------

@router.get("/offices", response_model=list[OfficeOut])
def list_offices(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return list(db.scalars(select(Office).order_by(Office.name)))


@router.get("/offices/geofences", response_model=list[OfficeGeofenceOut])
def office_geofences(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Active office locations and radii used to display check-in maps."""
    return list(db.scalars(select(Office).where(Office.is_active.is_(True)).order_by(Office.name)))


@router.get("/offices/names")
def office_names(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Return names only for callers that don't need the geofence map."""
    return [{"id": o.id, "name": o.name}
            for o in db.scalars(select(Office).where(Office.is_active.is_(True)).order_by(Office.name))]


@router.post("/offices", response_model=OfficeOut, status_code=201)
def create_office(body: OfficeIn, actor: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    office = Office(**body.model_dump(mode="json"))
    db.add(office)
    db.flush()
    audit(db, actor, "office.created", "office", office.id, body.model_dump(mode="json"))
    db.commit()
    return office


@router.put("/offices/{office_id}", response_model=OfficeOut)
def update_office(office_id: int, body: OfficeIn, actor: User = Depends(require_super_admin),
                  db: Session = Depends(get_db)):
    office = db.get(Office, office_id)
    if office is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Office not found")
    before = OfficeOut.model_validate(office).model_dump(mode="json", exclude={"networks"})
    after = body.model_dump(mode="json")
    for field, value in after.items():
        setattr(office, field, value)
    # Existing sessions keep their recorded distance; only future check-ins use the new geofence.
    audit(db, actor, "office.updated", "office", office.id, {"before": before, "after": after})
    db.commit()
    return office


# ---------- Authorized office Wi-Fi access points ----------

@router.put("/offices/{office_id}/wifi-settings", response_model=OfficeWifiSettingsIn)
def update_office_wifi_settings(
    office_id: int,
    body: OfficeWifiSettingsIn,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    office = db.get(Office, office_id)
    if office is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Office not found")
    office.wifi_min_rssi = body.wifi_min_rssi
    audit(db, actor, "office.wifi_threshold_updated", "office", office.id,
          {"wifi_min_rssi": body.wifi_min_rssi})
    db.commit()
    return OfficeWifiSettingsIn(wifi_min_rssi=office.wifi_min_rssi)


@router.post("/offices/{office_id}/networks", response_model=OfficeNetworkOut, status_code=201)
def add_office_network(office_id: int, body: OfficeNetworkIn,
                       actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    office = db.get(Office, office_id)
    if office is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Office not found")
    existing = db.scalar(select(OfficeNetwork).where(OfficeNetwork.bssid == body.bssid))
    if existing is not None:
        owner = "this office" if existing.office_id == office.id else existing.office.name
        raise HTTPException(status.HTTP_409_CONFLICT, f"That access point is already registered for {owner}.")
    network = OfficeNetwork(
        office_id=office.id, ssid=body.ssid, bssid=body.bssid, created_by_id=actor.id,
    )
    db.add(network)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "That BSSID is already registered for an office.")
    audit(db, actor, "office.network_added", "office", office.id,
          {"network_id": network.id})
    db.commit()
    return network


@router.delete("/offices/{office_id}/networks/{network_id}", response_model=Message)
def remove_office_network(office_id: int, network_id: int, actor: User = Depends(require_admin),
                          db: Session = Depends(get_db)):
    network = db.get(OfficeNetwork, network_id)
    if network is None or network.office_id != office_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Network not found")
    audit(db, actor, "office.network_removed", "office", office_id,
          {"network_id": network.id})
    db.delete(network)
    db.commit()
    return Message(message="Network removed")


# ---------- Company settings ----------

@router.get("/settings", response_model=CompanySettingsIO)
def read_settings(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    settings = get_company_settings(db)
    organization = db.get(Organization, settings.tenant_id)
    return CompanySettingsIO(
        company_name=settings.company_name,
        email_domain=organization.email_domain if organization else None,
        timezone=settings.timezone,
        max_gps_accuracy_m=settings.max_gps_accuracy_m,
        weekend_days=settings.weekend_days,
        location_check_interval_hours=settings.location_check_interval_hours,
        presence_check_interval_minutes=settings.presence_check_interval_minutes,
    )


@router.put("/settings", response_model=CompanySettingsIO)
def update_settings(body: CompanySettingsIO, actor: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    settings = get_company_settings(db)
    organization = db.get(Organization, settings.tenant_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    if organization.slug == VENXR_ORGANIZATION_SLUG and body.email_domain != VENXR_EMAIL_DOMAIN:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Venxr work email domain is fixed to @{VENXR_EMAIL_DOMAIN}.",
        )
    if body.email_domain:
        conflicting = db.scalar(select(Organization).where(
            Organization.email_domain == body.email_domain,
            Organization.id != organization.id,
        ))
        if conflicting:
            raise HTTPException(status.HTTP_409_CONFLICT, "That email domain belongs to another organization")
    for field, value in body.model_dump(exclude={
        "email_domain", "location_check_interval_hours", "presence_check_interval_minutes",
    }).items():
        setattr(settings, field, value)
    organization.name = body.company_name
    organization.email_domain = body.email_domain
    audit(db, actor, "settings.updated", "company_settings", settings.id, body.model_dump())
    db.commit()
    return settings


@router.put("/settings/location-monitoring", response_model=CompanySettingsIO)
def update_location_monitoring(
    body: LocationMonitoringIn,
    actor: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    settings = get_company_settings(db)
    settings.location_check_interval_hours = body.location_check_interval_hours
    if body.presence_check_interval_minutes is not None:
        settings.presence_check_interval_minutes = body.presence_check_interval_minutes
    audit(
        db, actor, "settings.location_monitoring_updated", "company_settings", settings.id,
        {"location_check_interval_hours": body.location_check_interval_hours,
         "presence_check_interval_minutes": settings.presence_check_interval_minutes},
    )
    db.commit()
    organization = db.get(Organization, settings.tenant_id)
    return CompanySettingsIO(
        company_name=settings.company_name,
        email_domain=organization.email_domain if organization else None,
        timezone=settings.timezone,
        max_gps_accuracy_m=settings.max_gps_accuracy_m,
        weekend_days=settings.weekend_days,
        location_check_interval_hours=settings.location_check_interval_hours,
        presence_check_interval_minutes=settings.presence_check_interval_minutes,
    )


# ---------- Holidays ----------

@router.get("/holidays", response_model=list[HolidayOut])
def list_holidays(year: int | None = None, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    query = select(Holiday).order_by(Holiday.date)
    if year:
        query = query.where(Holiday.date.between(date(year, 1, 1), date(year, 12, 31)))
    return list(db.scalars(query))


@router.post("/holidays", response_model=HolidayOut, status_code=201)
def add_holiday(body: HolidayIn, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(Holiday).where(Holiday.date == body.date)):
        raise HTTPException(status.HTTP_409_CONFLICT, "There is already a holiday on this date")
    holiday = Holiday(date=body.date, name=body.name)
    db.add(holiday)
    db.flush()
    audit(db, actor, "holiday.created", "holiday", holiday.id, {"date": body.date.isoformat(), "name": body.name})
    db.commit()
    return holiday


@router.delete("/holidays/{holiday_id}", response_model=Message)
def delete_holiday(holiday_id: int, actor: User = Depends(require_admin), db: Session = Depends(get_db)):
    holiday = db.get(Holiday, holiday_id)
    if holiday is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Holiday not found")
    db.delete(holiday)
    audit(db, actor, "holiday.deleted", "holiday", holiday_id)
    db.commit()
    return Message(message="Holiday removed")


# ---------- Audit log ----------

class AuditOut(BaseModel):
    id: int
    actor: str | None
    action: str
    entity_type: str
    entity_id: int | None
    details: dict | None
    created_at: str


@router.get("/audit-logs", response_model=list[AuditOut])
def audit_logs(limit: int = Query(default=100, ge=1, le=500), _: User = Depends(require_admin),
               db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))
    return [AuditOut(id=r.id, actor=r.actor.full_name if r.actor else "System", action=r.action,
                     entity_type=r.entity_type, entity_id=r.entity_id, details=r.details,
                     created_at=r.created_at.isoformat()) for r in rows]
