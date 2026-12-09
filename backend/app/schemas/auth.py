"""Authentication and account schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import EmailStr, Field, field_validator, model_validator

from app.models.enums import Role
from app.schemas.common import APIModel


class LoginRequest(APIModel):
    """Sign in with a username (preferred) or a legacy email address."""

    username: str | None = Field(default=None, min_length=3, max_length=40)
    email: EmailStr | None = None
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else None

    @field_validator("username")
    @classmethod
    def normalize_username(cls, value: str | None) -> str | None:
        return value.strip().lower() if value else None

    @model_validator(mode="after")
    def require_identifier(self) -> "LoginRequest":
        if not self.username and not self.email:
            raise ValueError("Enter your username.")
        return self


class RefreshRequest(APIModel):
    refresh_token: str = Field(min_length=20)


class LogoutRequest(APIModel):
    refresh_token: str | None = None
    all_sessions: bool = False


class ChangePasswordRequest(APIModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain both letters and numbers.")
        return value


class RecoveryRequest(APIModel):
    username: str = Field(min_length=3, max_length=40)
    recovery_code: str = Field(min_length=8, max_length=64)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
            raise ValueError("Password must contain both letters and numbers.")
        return value


class RegenerateRecoveryCodesRequest(APIModel):
    current_password: str = Field(min_length=1, max_length=128)


class UserOut(APIModel):
    id: uuid.UUID
    username: str
    email: EmailStr | None = None
    full_name: str
    phone: str | None = None
    role: Role
    is_active: bool
    must_change_password: bool = False
    locale: str
    created_at: datetime
    last_login_at: datetime | None = None


class SessionOut(APIModel):
    id: uuid.UUID
    user_agent: str | None = None
    ip_address: str | None = None
    created_at: datetime
    expires_at: datetime
    current: bool = False


class SessionList(APIModel):
    items: list[SessionOut]
    total: int


class TokenPair(APIModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class LoginResponse(TokenPair):
    pass


class RecoveryCodes(APIModel):
    recovery_codes: list[str]
    expires_at: datetime | None = None


class RecoveryResponse(TokenPair):
    recovery_codes: list[str]
