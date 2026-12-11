from datetime import date

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import UserOut
from app.enums import Role


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=200)
    requested_role: Role = Role.EMPLOYEE
    birth_date: date | None = None
    phone: str | None = Field(default=None, max_length=30)

    @field_validator("requested_role")
    @classmethod
    def public_roles_only(cls, value: Role) -> Role:
        if value == Role.SUPER_ADMIN:
            raise ValueError("The first Super-admin is created during company setup")
        return value

    @field_validator("birth_date")
    @classmethod
    def birth_date_not_in_future(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Birth date cannot be in the future")
        return value


class RegisterCompanyIn(BaseModel):
    company_name: str = Field(min_length=2, max_length=120)
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=12, max_length=200)


class GoogleCredentialIn(BaseModel):
    credential: str = Field(min_length=1, max_length=8192)


class GoogleAuthResult(BaseModel):
    pending_approval: bool
    access_token: str | None = None
    user: UserOut | None = None
    message: str


class RegistrationOut(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    requested_role: Role
    created_at: str
    birth_date: date | None
    phone: str | None
    has_photo: bool


class RejectRegistrationIn(BaseModel):
    reason: str = Field(min_length=2, max_length=500)
