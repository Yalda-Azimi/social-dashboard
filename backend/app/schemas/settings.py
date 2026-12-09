"""Platform settings schemas."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field

from app.schemas.common import APIModel


class SettingsOut(APIModel):
    platform_name: str
    reporting_timezone: str
    week_start_day: int
    parent_can_view_notes: bool
    parent_can_view_subjects: bool
    report_edit_same_day_only: bool
    minimum_booking_lead_minutes: int
    student_cancel_cutoff_hours: int
    allow_student_reschedule: bool
    ai_enabled: bool
    ai_provider: str
    environment: str


class SettingsUpdate(APIModel):
    platform_name: str | None = Field(default=None, min_length=2, max_length=100)
    reporting_timezone: str | None = Field(default=None, max_length=64)
    week_start_day: int | None = Field(default=None, ge=0, le=6)
    parent_can_view_notes: bool | None = None
    parent_can_view_subjects: bool | None = None
    report_edit_same_day_only: bool | None = None
    minimum_booking_lead_minutes: int | None = Field(default=None, ge=0, le=10080)
    student_cancel_cutoff_hours: int | None = Field(default=None, ge=0, le=720)
    allow_student_reschedule: bool | None = None


class SettingItemOut(APIModel):
    key: str
    value: object
    description: str | None = None
    updated_at: datetime | None = None
    updated_by: uuid.UUID | None = None
