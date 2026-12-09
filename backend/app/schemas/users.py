"""User, profile and administrator schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import EmailStr, Field, field_validator, model_validator

from app.models.enums import Role
from app.schemas.auth import UserOut
from app.schemas.common import APIModel


class ConsultantProfileOut(APIModel):
    title: str
    bio: str | None = None
    timezone: str
    appointment_duration_minutes: int
    interval_minutes: int
    parent_can_view_notes: bool | None = None
    parent_can_view_subjects: bool | None = None
    parent_can_view_study_minutes: bool | None = None
    parent_can_view_test_counts: bool | None = None
    parent_can_view_appointments: bool | None = None
    minimum_booking_lead_minutes: int


class StudentProfileOut(APIModel):
    grade_level: str | None = None
    school: str | None = None
    date_of_birth: date | None = None
    enrollment_date: date | None = None
    consultant_id: uuid.UUID | None = None
    consultant_name: str | None = None


class ParentProfileOut(APIModel):
    occupation: str | None = None
    alternate_phone: str | None = None


class ChildSummary(APIModel):
    id: uuid.UUID
    full_name: str
    email: EmailStr | None = None
    username: str | None = None
    grade_level: str | None = None
    school: str | None = None
    relationship_label: str | None = None
    is_primary: bool = True


class ParentLinkOut(APIModel):
    id: uuid.UUID
    parent_id: uuid.UUID
    parent_name: str
    parent_email: EmailStr | None = None
    student_id: uuid.UUID
    student_name: str
    relationship_label: str
    is_primary: bool
    created_at: datetime


class ProfileOut(APIModel):
    user: UserOut
    consultant_profile: ConsultantProfileOut | None = None
    student_profile: StudentProfileOut | None = None
    parent_profile: ParentProfileOut | None = None
    children: list[ChildSummary] = []
    linked_students: list[ChildSummary] = []


class ProfileUpdate(APIModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    locale: str | None = Field(default=None, pattern="^(en|fa)$")


class ConsultantSelfUpdate(APIModel):
    title: str | None = Field(default=None, max_length=120)
    bio: str | None = Field(default=None, max_length=2000)
    timezone: str | None = Field(default=None, max_length=64)
    appointment_duration_minutes: int | None = Field(default=None, ge=5, le=240)
    interval_minutes: int | None = Field(default=None, ge=5, le=240)
    parent_can_view_notes: bool | None = None
    parent_can_view_subjects: bool | None = None
    parent_can_view_study_minutes: bool | None = None
    parent_can_view_test_counts: bool | None = None
    parent_can_view_appointments: bool | None = None
    minimum_booking_lead_minutes: int | None = Field(default=None, ge=0, le=10080)


class StudentSummary(APIModel):
    id: uuid.UUID
    full_name: str
    email: EmailStr | None = None
    username: str | None = None
    phone: str | None = None
    grade_level: str | None = None
    school: str | None = None
    date_of_birth: date | None = None
    enrollment_date: date | None = None
    notes_private: str | None = None
    is_active: bool
    consultant_id: uuid.UUID | None = None
    consultant_name: str | None = None
    parents: list[ChildSummary] = []


class StudentProfileUpdate(APIModel):
    grade_level: str | None = Field(default=None, max_length=60)
    school: str | None = Field(default=None, max_length=150)
    date_of_birth: date | None = None
    notes_private: str | None = Field(default=None, max_length=4000)


class AdminUserCreate(APIModel):
    username: str | None = Field(default=None, min_length=3, max_length=40)
    email: EmailStr | None = None
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    role: Role
    phone: str | None = Field(default=None, max_length=30)
    locale: str = Field(default="en", pattern="^(en|fa)$")
    # role-specific optional payloads
    consultant_title: str | None = None
    consultant_timezone: str | None = None
    grade_level: str | None = None
    school: str | None = None
    consultant_id: uuid.UUID | None = None
    occupation: str | None = None
    link_student_ids: list[uuid.UUID] = []

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else None

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else None

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain both letters and numbers.")
        return value

    @model_validator(mode="after")
    def require_identifier(self) -> "AdminUserCreate":
        if not self.username and not self.email:
            raise ValueError("Provide a username for the account.")
        return self


class AdminUserUpdate(APIModel):
    username: str | None = Field(default=None, min_length=3, max_length=40)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    is_active: bool | None = None
    locale: str | None = Field(default=None, pattern="^(en|fa)$")
    reset_password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("reset_password")
    @classmethod
    def password_strength(cls, value: str | None) -> str | None:
        if value is not None and (
            not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value)
        ):
            raise ValueError("Password must contain both letters and numbers.")
        return value


class AdminUserOut(UserOut):
    created_at: datetime
    consultant_id: uuid.UUID | None = None
    grade_level: str | None = None
    children_count: int = 0


class ParentLinkCreate(APIModel):
    parent_id: uuid.UUID
    student_id: uuid.UUID
    relationship_label: str = Field(default="Guardian", max_length=40)
    is_primary: bool = True


class ParentLinkUpdate(APIModel):
    relationship_label: str | None = Field(default=None, max_length=40)
    is_primary: bool | None = None


class AdminStats(APIModel):
    total_users: int
    total_students: int
    total_parents: int
    total_consultants: int
    active_accounts: int
    inactive_accounts: int
    appointments_today: int
    appointments_this_week: int
    reports_today: int
    new_contact_requests: int


class AdminUserList(APIModel):
    items: list[AdminUserOut]
    total: int
    page: int
    page_size: int


class LinkCandidates(APIModel):
    parents: list[ChildSummary]
    students: list[ChildSummary]


class BulkLinkResult(APIModel):
    created: int
    skipped: int
    links: list[ParentLinkOut]
