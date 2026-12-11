"""Company configuration: office geofences, settings, holidays and the audit log."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin, require_super_admin
from app.models import AuditLog, Holiday, Office, Organization, User
from app.schemas.admin import (
    CompanySettingsIO, HolidayIn, HolidayOut, LocationMonitoringIn, OfficeGeofenceOut, OfficeIn, OfficeOut,
)
from app.schemas.common import Message
from app.services.notify import audit
from app.services.settings import get_company_settings

router = APIRouter(prefix="/api", tags=["admin"])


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
    office = Office(**body.model_dump())
    db.add(office)
    db.flush()
    audit(db, actor, "office.created", "office", office.id, body.model_dump())
    db.commit()
    return office


@router.put("/offices/{office_id}", response_model=OfficeOut)
def update_office(office_id: int, body: OfficeIn, actor: User = Depends(require_super_admin),
                  db: Session = Depends(get_db)):
    office = db.get(Office, office_id)
    if office is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Office not found")
    before = OfficeOut.model_validate(office).model_dump()
    for field, value in body.model_dump().items():
        setattr(office, field, value)
    # Existing sessions keep their recorded distance; only future check-ins use the new geofence.
    audit(db, actor, "office.updated", "office", office.id, {"before": before, "after": body.model_dump()})
    db.commit()
    return office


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
    )


@router.put("/settings", response_model=CompanySettingsIO)
def update_settings(body: CompanySettingsIO, actor: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    settings = get_company_settings(db)
    organization = db.get(Organization, settings.tenant_id)
    if organization is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Organization not found")
    if body.email_domain:
        conflicting = db.scalar(select(Organization).where(
            Organization.email_domain == body.email_domain,
            Organization.id != organization.id,
        ))
        if conflicting:
            raise HTTPException(status.HTTP_409_CONFLICT, "That email domain belongs to another organization")
    for field, value in body.model_dump(exclude={"email_domain", "location_check_interval_hours"}).items():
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
    audit(
        db, actor, "settings.location_monitoring_updated", "company_settings", settings.id,
        {"location_check_interval_hours": body.location_check_interval_hours},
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
