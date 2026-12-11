from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.enums import Role


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserBrief(ORMModel):
    """Minimal, non-sensitive view of a person — safe to show to any colleague."""

    id: int
    full_name: str
    designation: str | None = None
    department_name: str | None = None
    has_photo: bool = False

    @classmethod
    def of(cls, user) -> "UserBrief | None":
        if user is None:
            return None
        return cls(id=user.id, full_name=user.full_name, designation=user.designation,
                   department_name=user.department.name if user.department else None,
                   has_photo=user.photo_file_id is not None)


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: Role
    designation: str | None
    department_id: int | None
    department_name: str | None
    manager: UserBrief | None
    joining_date: date | None
    birth_date: date | None
    phone: str | None
    has_photo: bool
    is_active: bool
    must_change_password: bool
    location_consent_at: datetime | None
    location_monitoring_consent_at: datetime | None
    # True once the person agreed to the current monitoring text, including Android Wi-Fi checks.
    presence_tracking_consent: bool = False

    @classmethod
    def of(cls, user) -> "UserOut":
        return cls(
            id=user.id, email=user.email, full_name=user.full_name, role=user.role,
            designation=user.designation, department_id=user.department_id,
            department_name=user.department.name if user.department else None,
            manager=UserBrief.of(user.manager), joining_date=user.joining_date,
            birth_date=user.birth_date, phone=user.phone,
            has_photo=user.photo_file_id is not None, is_active=user.is_active,
            must_change_password=user.must_change_password, location_consent_at=user.location_consent_at,
            location_monitoring_consent_at=user.location_monitoring_consent_at,
            presence_tracking_consent=(
                user.location_monitoring_consent_at is not None
                and (user.location_monitoring_consent_version or 0) >= 3
            ),
        )


class Message(BaseModel):
    message: str
