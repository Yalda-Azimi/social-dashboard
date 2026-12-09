"""Scheduling API schemas."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time

from pydantic import Field, field_validator, model_validator

from app.models.enums import AppointmentStatus, ChangeRequestStatus
from app.schemas.common import APIModel, UserBrief


def _require_aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        raise ValueError("Datetime values must include a timezone offset (UTC recommended).")
    return value


class AvailabilityWindowCreate(APIModel):
    weekday: int | None = Field(default=None, ge=0, le=6)
    specific_date: date | None = None
    start_time: time
    end_time: time
    appointment_duration_minutes: int = Field(default=30, ge=5, le=240)
    interval_minutes: int = Field(default=30, ge=5, le=240)
    timezone: str = Field(default="Asia/Tehran", max_length=64)
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def validate_window(self) -> "AvailabilityWindowCreate":
        if self.specific_date is None and self.weekday is None:
            raise ValueError("Provide a weekday for recurring availability or a specific_date.")
        if self.specific_date is not None:
            self.weekday = self.specific_date.weekday()
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        window_minutes = (
            self.end_time.hour * 60 + self.end_time.minute
            - (self.start_time.hour * 60 + self.start_time.minute)
        )
        if self.appointment_duration_minutes > window_minutes:
            raise ValueError("Appointment duration cannot exceed the availability window.")
        if self.effective_from and self.effective_to and self.effective_from > self.effective_to:
            raise ValueError("effective_from cannot be after effective_to.")
        return self


class AvailabilityBatchCreate(APIModel):
    windows: list[AvailabilityWindowCreate] = Field(min_length=1, max_length=60)


class AvailabilityWindowUpdate(APIModel):
    start_time: time | None = None
    end_time: time | None = None
    appointment_duration_minutes: int | None = Field(default=None, ge=5, le=240)
    interval_minutes: int | None = Field(default=None, ge=5, le=240)
    timezone: str | None = Field(default=None, max_length=64)
    effective_from: date | None = None
    effective_to: date | None = None
    is_active: bool | None = None


class AvailabilityWindowOut(APIModel):
    id: uuid.UUID
    consultant_id: uuid.UUID
    weekday: int
    specific_date: date | None
    start_time: time
    end_time: time
    appointment_duration_minutes: int
    interval_minutes: int
    timezone: str
    effective_from: date | None
    effective_to: date | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BlockedPeriodCreate(APIModel):
    starts_at: datetime
    ends_at: datetime
    reason: str | None = Field(default=None, max_length=255)

    _aware = field_validator("starts_at", "ends_at")(_require_aware)

    @model_validator(mode="after")
    def validate_period(self) -> "BlockedPeriodCreate":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at.")
        return self


class BlockedPeriodOut(APIModel):
    id: uuid.UUID
    consultant_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None
    created_at: datetime


class SlotOut(APIModel):
    starts_at: datetime
    ends_at: datetime
    local_start: str
    local_end: str
    timezone: str
    duration_minutes: int
    available: bool = True


class SlotListResponse(APIModel):
    consultant_id: uuid.UUID
    timezone: str
    from_date: date
    to_date: date
    slots: list[SlotOut]


class AppointmentCreate(APIModel):
    starts_at: datetime
    student_id: uuid.UUID | None = None
    reason: str | None = Field(default=None, max_length=500)

    _aware = field_validator("starts_at")(_require_aware)


class ConsultantAppointmentCreate(APIModel):
    student_id: uuid.UUID
    starts_at: datetime
    duration_minutes: int | None = Field(default=None, ge=5, le=240)
    reason: str | None = Field(default=None, max_length=500)
    consultant_notes: str | None = Field(default=None, max_length=4000)
    status: AppointmentStatus = AppointmentStatus.CONFIRMED

    _aware = field_validator("starts_at")(_require_aware)

    @field_validator("status")
    @classmethod
    def allowed_initial_status(cls, value: AppointmentStatus) -> AppointmentStatus:
        if value not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
            raise ValueError("A new appointment can only be pending or confirmed.")
        return value


class AppointmentReschedule(APIModel):
    new_starts_at: datetime
    reason: str | None = Field(default=None, max_length=500)
    notify: bool = True

    _aware = field_validator("new_starts_at")(_require_aware)


class AppointmentCancel(APIModel):
    reason: str | None = Field(default=None, max_length=500)


class AppointmentStatusUpdate(APIModel):
    status: AppointmentStatus
    consultant_notes: str | None = Field(default=None, max_length=4000)
    reason: str | None = Field(default=None, max_length=500)

    @field_validator("status")
    @classmethod
    def allowed_target_status(cls, value: AppointmentStatus) -> AppointmentStatus:
        if value not in (
            AppointmentStatus.CONFIRMED,
            AppointmentStatus.COMPLETED,
            AppointmentStatus.NO_SHOW,
            AppointmentStatus.CANCELLED,
        ):
            raise ValueError("Unsupported status transition.")
        return value


class AppointmentEventOut(APIModel):
    id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID | None
    actor_name: str | None = None
    details: dict | None = None
    created_at: datetime


class ChangeRequestCreate(APIModel):
    preferred_starts_at: datetime | None = None
    note: str | None = Field(default=None, max_length=500)

    _aware = field_validator("preferred_starts_at")(_require_aware)


class ChangeRequestDecision(APIModel):
    new_starts_at: datetime | None = None
    consultant_note: str | None = Field(default=None, max_length=500)

    _aware = field_validator("new_starts_at")(_require_aware)


class ChangeRequestOut(APIModel):
    id: uuid.UUID
    appointment_id: uuid.UUID
    requested_by: uuid.UUID
    requested_by_name: str | None = None
    status: ChangeRequestStatus
    previous_status: AppointmentStatus
    preferred_starts_at: datetime | None
    student_note: str | None
    consultant_note: str | None
    created_at: datetime
    resolved_at: datetime | None
    new_appointment_id: uuid.UUID | None
    appointment: "AppointmentOut | None" = None


class AppointmentOut(APIModel):
    id: uuid.UUID
    consultant: UserBrief
    student: UserBrief
    starts_at: datetime
    ends_at: datetime
    duration_minutes: int
    status: AppointmentStatus
    reason: str | None = None
    consultant_notes: str | None = None
    source: str
    created_at: datetime
    updated_at: datetime
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    pending_change_request: ChangeRequestOut | None = None
    can_cancel: bool = False
    can_request_change: bool = False


class AppointmentDetail(AppointmentOut):
    events: list[AppointmentEventOut] = []


class AppointmentListResponse(APIModel):
    items: list[AppointmentOut]
    total: int


class ChangeOptionsResponse(APIModel):
    appointment_id: uuid.UUID
    current_starts_at: datetime
    timezone: str
    options: list[SlotOut]


class ChangeRequestListResponse(APIModel):
    items: list[ChangeRequestOut]
    total: int


ChangeRequestOut.model_rebuild()
