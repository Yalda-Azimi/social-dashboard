"""Notification and parent-contact request schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.models.enums import ContactCategory, ContactRequestStatus, NotificationType
from app.schemas.common import APIModel, UserBrief


class ContactRequestCreate(APIModel):
    category: ContactCategory
    student_id: uuid.UUID | None = None
    description: str = Field(min_length=10, max_length=4000)
    contact_phone: str = Field(min_length=5, max_length=30)
    preferred_contact_at: datetime | None = None
    preferred_time_note: str | None = Field(default=None, max_length=200)
    priority: str = Field(default="normal", pattern="^(normal|high)$")

    @field_validator("preferred_contact_at")
    @classmethod
    def aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("preferred_contact_at must include a timezone offset.")
        return value

    @field_validator("contact_phone")
    @classmethod
    def phone_format(cls, value: str) -> str:
        cleaned = value.strip()
        allowed = set("+0123456789 ()-")
        if any(char not in allowed for char in cleaned):
            raise ValueError("Phone number contains unsupported characters.")
        if sum(char.isdigit() for char in cleaned) < 5:
            raise ValueError("Phone number is too short.")
        return cleaned


class ContactRequestUpdate(APIModel):
    status: ContactRequestStatus
    outcome_notes: str | None = Field(default=None, max_length=4000)
    internal_notes: str | None = Field(default=None, max_length=4000)
    follow_up_at: datetime | None = None
    priority: str | None = Field(default=None, pattern="^(normal|high)$")

    @field_validator("status")
    @classmethod
    def allowed_status(cls, value: ContactRequestStatus) -> ContactRequestStatus:
        if value == ContactRequestStatus.NEW:
            raise ValueError("A request cannot be moved back to New.")
        return value

    @model_validator(mode="after")
    def require_outcome(self) -> "ContactRequestUpdate":
        if self.status == ContactRequestStatus.CONTACT_COMPLETED and not self.outcome_notes:
            raise ValueError("Record the call outcome before completing a contact request.")
        return self


class ContactRequestOut(APIModel):
    id: uuid.UUID
    parent: UserBrief
    student: UserBrief | None = None
    consultant: UserBrief
    category: ContactCategory
    description: str
    contact_phone: str
    preferred_contact_at: datetime | None = None
    preferred_time_note: str | None = None
    priority: str = "normal"
    follow_up_at: datetime | None = None
    internal_notes: str | None = None
    status: ContactRequestStatus
    outcome_notes: str | None = None
    acknowledged_at: datetime | None = None
    contact_completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ContactRequestListResponse(APIModel):
    items: list[ContactRequestOut]
    total: int
    counts_by_status: dict[str, int] = {}


class NotificationOut(APIModel):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    data: dict | None = None
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(APIModel):
    items: list[NotificationOut]
    total: int
    unread_count: int


class NotificationPreferenceOut(APIModel):
    in_app_enabled: bool
    appointment_updates: bool
    report_updates: bool
    parent_requests: bool
    email_updates: bool


class NotificationPreferenceUpdate(APIModel):
    in_app_enabled: bool | None = None
    appointment_updates: bool | None = None
    report_updates: bool | None = None
    parent_requests: bool | None = None
    email_updates: bool | None = None


class UnreadCount(APIModel):
    unread_count: int
