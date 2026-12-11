from datetime import date

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import ORMModel


class OfficeIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    address: str | None = Field(default=None, max_length=255)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    radius_m: int = Field(ge=20, le=5000)
    is_active: bool = True


class OfficeOut(ORMModel):
    id: int
    name: str
    address: str | None
    latitude: float
    longitude: float
    radius_m: int
    is_active: bool


class OfficeGeofenceOut(ORMModel):
    id: int
    name: str
    latitude: float
    longitude: float
    radius_m: int


class CompanySettingsIO(ORMModel):
    company_name: str = Field(min_length=1, max_length=120)
    timezone: str = Field(min_length=1, max_length=64)
    max_gps_accuracy_m: int = Field(ge=10, le=1000)
    weekend_days: str = Field(max_length=20)

    @field_validator("timezone")
    @classmethod
    def valid_timezone(cls, value: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown timezone")
        return value

    @field_validator("weekend_days")
    @classmethod
    def valid_weekend(cls, value: str) -> str:
        parts = [p.strip() for p in value.split(",") if p.strip()]
        if not all(p.isdigit() and 1 <= int(p) <= 7 for p in parts):
            raise ValueError("Use ISO weekday numbers 1-7, comma separated (6=Sat, 7=Sun)")
        return ",".join(sorted(set(parts)))


class HolidayIn(BaseModel):
    date: date
    name: str = Field(min_length=2, max_length=120)


class HolidayOut(ORMModel):
    id: int
    date: date
    name: str
