import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import InviteStatus, UserRole


class SetupStatusResponse(BaseModel):
    needs_setup: bool


class SetupBootstrapRequest(BaseModel):
    institution_name: str = Field(min_length=2, max_length=200)
    short_name: str = Field(min_length=2, max_length=40)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    affiliating_university: str = Field(min_length=2, max_length=200)
    established_year: int | None = Field(default=None, ge=1800, le=2100)
    academic_year_label: str = Field(min_length=4, max_length=20, examples=["2026-27"])
    academic_year_start: date
    academic_year_end: date
    admin_full_name: str = Field(min_length=2, max_length=150)
    admin_email: EmailStr
    admin_password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    designation: str | None = Field(default=None, max_length=120)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    department_id: uuid.UUID | None
    full_name: str
    email: str
    role: UserRole
    designation: str | None
    employee_id: str | None
    is_active: bool
    last_login_at: datetime | None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


class InviteCreateRequest(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=150)


class InviteAcceptRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    designation: str | None = Field(default=None, max_length=120)
    employee_id: str | None = Field(default=None, max_length=60)


class InviteDetailsResponse(BaseModel):
    email: str
    full_name: str | None
    role: UserRole
    department_id: uuid.UUID
    department_name: str
    institution_name: str
    status: InviteStatus
    expires_at: datetime


class InviteResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: UserRole
    department_id: uuid.UUID
    status: InviteStatus
    expires_at: datetime
    invite_link: str | None = None
    email_sent: bool = False
    email_note: str | None = None
