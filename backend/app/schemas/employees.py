from datetime import date

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.enums import Role


class BirthDateFields(BaseModel):
    birth_date: date | None = None

    @field_validator("birth_date")
    @classmethod
    def birth_date_not_in_future(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Birth date cannot be in the future")
        return value


class EmployeeCreate(BirthDateFields):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    role: Role = Role.EMPLOYEE
    designation: str | None = Field(default=None, max_length=120)
    department_id: int | None = None
    manager_id: int | None = None
    joining_date: date | None = None
    phone: str | None = Field(default=None, max_length=30)


class EmployeeUpdate(BirthDateFields):
    """Fields HR can change. Anything omitted is left untouched."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    designation: str | None = Field(default=None, max_length=120)
    department_id: int | None = None
    manager_id: int | None = None
    joining_date: date | None = None
    phone: str | None = Field(default=None, max_length=30)
    is_active: bool | None = None


class SelfProfileUpdate(BirthDateFields):
    """The only fields an employee may change about themselves."""

    phone: str | None = Field(default=None, max_length=30)


class EmployeeCreated(BaseModel):
    id: int
    email: str
    temporary_password: str
    email_sent: bool | None = None
    email_error: str | None = None


class ImportRowResult(BaseModel):
    row: int
    email: str
    status: str               # created | updated | error
    message: str | None = None
    temporary_password: str | None = None
    email_sent: bool | None = None


class ImportResult(BaseModel):
    created: int
    updated: int
    errors: int
    rows: list[ImportRowResult]


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class DepartmentOut(BaseModel):
    id: int
    name: str
    headcount: int = 0
