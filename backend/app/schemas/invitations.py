"""Invitation and enrollment API schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.models.enums import InvitationType, Role
from app.schemas.common import APIModel
from app.schemas.auth import UserOut


class InvitationCreate(APIModel):
    type: InvitationType
    full_name: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=255)
    student_id: uuid.UUID | None = None
    parent_id: uuid.UUID | None = None
    consultant_id: uuid.UUID | None = None
    grade_level: str | None = Field(default=None, max_length=60)
    school: str | None = Field(default=None, max_length=150)
    note: str | None = Field(default=None, max_length=255)
    user_id: uuid.UUID | None = None
    expires_in_days: int = Field(default=7, ge=1, le=30)
    max_uses: int = Field(default=1, ge=1, le=5)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else None

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        return " ".join(value.split()) if value else None

    @model_validator(mode="after")
    def validate_shape(self) -> "InvitationCreate":
        if self.type in (InvitationType.PARENT_LINK, InvitationType.PARENT_ENROLLMENT) and not self.student_id:
            raise ValueError("A student must be selected for parent invitations.")
        if self.type == InvitationType.PASSWORD_RESET and not self.user_id:
            raise ValueError("A target user is required for password reset invitations.")
        return self


class InvitationOut(APIModel):
    id: uuid.UUID
    type: InvitationType
    role: Role | None = None
    full_name: str | None = None
    email: str | None = None
    student_id: uuid.UUID | None = None
    student_name: str | None = None
    parent_id: uuid.UUID | None = None
    consultant_id: uuid.UUID | None = None
    grade_level: str | None = None
    school: str | None = None
    note: str | None = None
    max_uses: int
    used_count: int
    failed_attempts: int
    expires_at: datetime
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime
    created_by_name: str | None = None
    status: str


class InvitationCreated(InvitationOut):
    code: str


class InvitationList(APIModel):
    items: list[InvitationOut]
    total: int


class ActivationRequest(APIModel):
    code: str = Field(min_length=8, max_length=64)
    username: str = Field(min_length=3, max_length=40)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=30)
    locale: str = Field(default="fa", pattern="^(en|fa)$")

    @field_validator("code")
    @classmethod
    def clean_code(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Invitation code is required.")
        return value.strip()

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Please enter your full name.")
        return cleaned

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain both letters and numbers.")
        return value


class ActivationResponse(APIModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
    recovery_codes: list[str]
    enrollment_type: InvitationType


class ParentLinkRequest(APIModel):
    code: str = Field(min_length=8, max_length=64)
    relationship_label: str = Field(default="Guardian", max_length=40)


class ParentLinkResult(APIModel):
    message: str
    student_id: uuid.UUID
    student_name: str
    relationship_label: str


class ResetPasswordRequest(APIModel):
    code: str = Field(min_length=8, max_length=64)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain both letters and numbers.")
        return value


class RecoveryCodesOut(APIModel):
    recovery_codes: list[str]
    expires_at: datetime
