from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ORMModel
from app.services.geofence import normalize_boundary
from app.schemas.network import WifiAccessPointIn


class OfficeIn(BaseModel):
    """A circle needs latitude/longitude/radius; a rectangle needs 4 `boundary` corners.

    For a rectangle the centre is computed from the corners, so latitude/longitude may be omitted.
    """

    name: str = Field(min_length=2, max_length=120)
    address: str | None = Field(default=None, max_length=255)
    geofence_type: Literal["CIRCLE", "POLYGON"] = "CIRCLE"
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    radius_m: int = Field(default=100, ge=20, le=5000)
    boundary: list[tuple[float, float]] | None = None
    boundary_buffer_m: int = Field(default=20, ge=0, le=200)
    wifi_min_rssi: int = Field(default=-70, ge=-90, le=-30)
    is_active: bool = True

    @model_validator(mode="after")
    def check_shape(self):
        if self.geofence_type == "POLYGON":
            if not self.boundary:
                raise ValueError("Enter the 4 corner points of the office rectangle")
            corners, centre_lat, centre_lng = normalize_boundary(self.boundary)
            self.boundary = corners
            self.latitude, self.longitude = round(centre_lat, 7), round(centre_lng, 7)
        else:
            if self.latitude is None or self.longitude is None:
                raise ValueError("Enter the office latitude and longitude")
            self.boundary = None
        return self


class OfficeNetworkOut(ORMModel):
    id: int
    ssid: str
    bssid: str
    created_at: datetime


class OfficeOut(ORMModel):
    id: int
    name: str
    address: str | None
    latitude: float
    longitude: float
    radius_m: int
    geofence_type: Literal["CIRCLE", "POLYGON"]
    boundary: list[tuple[float, float]] | None
    boundary_buffer_m: int
    wifi_min_rssi: int
    is_active: bool
    networks: list[OfficeNetworkOut] = []


class OfficeGeofenceOut(ORMModel):
    id: int
    name: str
    latitude: float
    longitude: float
    radius_m: int
    geofence_type: Literal["CIRCLE", "POLYGON"]
    boundary: list[tuple[float, float]] | None
    boundary_buffer_m: int


class OfficeNetworkIn(WifiAccessPointIn):
    """Register one office access point by its Wi-Fi name and hardware address."""


class OfficeWifiSettingsIn(BaseModel):
    wifi_min_rssi: int = Field(ge=-90, le=-30)


class CompanySettingsIO(ORMModel):
    company_name: str = Field(min_length=1, max_length=120)
    email_domain: str | None = Field(default=None, max_length=253)
    timezone: str = Field(min_length=1, max_length=64)
    max_gps_accuracy_m: int = Field(ge=10, le=1000)
    weekend_days: str = Field(max_length=20)
    location_check_interval_hours: int = Field(default=2, ge=1, le=8)
    presence_check_interval_minutes: int = Field(default=5, ge=2, le=30)


    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown timezone")
        return value

    @field_validator("email_domain")
    @classmethod
    def normalized_email_domain(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        domain = value.strip().lower().rstrip(".")
        labels = domain.split(".")
        if len(labels) < 2 or any(
            not label or len(label) > 63 or label.startswith("-") or label.endswith("-")
            or not all(char.isalnum() or char == "-" for char in label)
            for label in labels
        ):
            raise ValueError("Enter a valid company email domain")
        return domain

    @field_validator("weekend_days")
    @classmethod
    def valid_weekend(cls, value: str) -> str:
        parts = [p.strip() for p in value.split(",") if p.strip()]
        if not all(p.isdigit() and 1 <= int(p) <= 7 for p in parts):
            raise ValueError("Use ISO weekday numbers 1-7, comma separated (6=Sat, 7=Sun)")
        return ",".join(sorted(set(parts)))


class LocationMonitoringIn(BaseModel):
    location_check_interval_hours: int = Field(ge=1, le=8)
    presence_check_interval_minutes: int | None = Field(default=None, ge=2, le=30)


class HolidayIn(BaseModel):
    date: date
    name: str = Field(min_length=2, max_length=120)


class HolidayOut(ORMModel):
    id: int
    date: date
    name: str
