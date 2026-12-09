"""Availability, blocked periods, appointments and change requests."""
from __future__ import annotations

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Time,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import (
    AppointmentEventType,
    AppointmentStatus,
    ChangeRequestStatus,
)
from app.models.types import db_enum

ACTIVE_STATUS_SQL = "status IN ('pending', 'confirmed', 'change_requested')"


class AvailabilityWindow(UUIDPrimaryKeyMixin, TimestampMixin):
    """A recurring weekday window or a date-specific one-off window.

    ``specific_date`` takes precedence over the recurring ``weekday`` rule.
    Windows are interpreted in the consultant's configured timezone.
    """

    __tablename__ = "availability_windows"
    __table_args__ = (
        CheckConstraint("weekday >= 0 AND weekday <= 6", name="weekday_range"),
        CheckConstraint("end_time > start_time", name="time_order"),
        CheckConstraint(
            "appointment_duration_minutes > 0 AND appointment_duration_minutes <= 240",
            name="duration_range",
        ),
        CheckConstraint("interval_minutes >= 5 AND interval_minutes <= 240", name="interval_range"),
        Index("ix_availability_consultant_weekday", "consultant_id", "weekday"),
        Index("ix_availability_consultant_date", "consultant_id", "specific_date"),
    )

    consultant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)  # Monday = 0
    specific_date: Mapped[date | None] = mapped_column(Date)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    appointment_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Tehran")
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    consultant: Mapped["User"] = relationship(foreign_keys=[consultant_id])


class BlockedPeriod(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "blocked_periods"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="period_order"),
        Index("ix_blocked_consultant_range", "consultant_id", "starts_at", "ends_at"),
    )

    consultant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )

    consultant: Mapped["User"] = relationship(foreign_keys=[consultant_id])


class Appointment(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="time_order"),
        CheckConstraint("duration_minutes > 0 AND duration_minutes <= 240", name="duration_range"),
        Index("ix_appointments_consultant_start", "consultant_id", "starts_at"),
        Index("ix_appointments_student_start", "student_id", "starts_at"),
        Index("ix_appointments_status", "status"),
        # Last line of defence against double booking.  Cancelled/completed
        # appointments are excluded so a released slot can be booked again.
        Index(
            "uq_appointments_active_slot",
            "consultant_id",
            "starts_at",
            unique=True,
            postgresql_where=text(ACTIVE_STATUS_SQL),
            sqlite_where=text(ACTIVE_STATUS_SQL),
        ),
    )

    consultant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[AppointmentStatus] = mapped_column(
        db_enum(AppointmentStatus), nullable=False, default=AppointmentStatus.PENDING
    )
    reason: Mapped[str | None] = mapped_column(String(500))
    consultant_notes: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="student_request")
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    cancellation_reason: Mapped[str | None] = mapped_column(String(500))

    consultant: Mapped["User"] = relationship(foreign_keys=[consultant_id])
    student: Mapped["User"] = relationship(foreign_keys=[student_id])
    events: Mapped[list["AppointmentEvent"]] = relationship(
        back_populates="appointment", cascade="all, delete-orphan", order_by="AppointmentEvent.created_at"
    )
    change_requests: Mapped[list["AppointmentChangeRequest"]] = relationship(
        back_populates="appointment", cascade="all, delete-orphan", foreign_keys="AppointmentChangeRequest.appointment_id"
    )


class AppointmentEvent(UUIDPrimaryKeyMixin):
    __tablename__ = "appointment_events"
    __table_args__ = (Index("ix_appointment_events_appointment", "appointment_id", "created_at"),)

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False
    )
    event_type: Mapped[AppointmentEventType] = mapped_column(db_enum(AppointmentEventType), nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    details: Mapped[dict | None] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    appointment: Mapped[Appointment] = relationship(back_populates="events")


class AppointmentChangeRequest(UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "appointment_change_requests"
    __table_args__ = (
        Index("ix_change_requests_status", "status"),
        Index("ix_change_requests_appointment", "appointment_id"),
        Index(
            "uq_change_requests_one_pending",
            "appointment_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
    )

    appointment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("appointments.id", ondelete="CASCADE"), nullable=False
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    preferred_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[ChangeRequestStatus] = mapped_column(
        db_enum(ChangeRequestStatus), nullable=False, default=ChangeRequestStatus.PENDING
    )
    previous_status: Mapped[AppointmentStatus] = mapped_column(
        db_enum(AppointmentStatus), nullable=False, default=AppointmentStatus.CONFIRMED
    )
    student_note: Mapped[str | None] = mapped_column(String(500))
    consultant_note: Mapped[str | None] = mapped_column(String(500))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    new_appointment_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("appointments.id", ondelete="SET NULL")
    )

    appointment: Mapped[Appointment] = relationship(
        back_populates="change_requests", foreign_keys=[appointment_id]
    )
    requester: Mapped["User"] = relationship(foreign_keys=[requested_by])


# Deferred, module-level imports for typing only.  Runtime resolution is handled
# by app.models.__init__ importing every module.
from app.models.user import User  # noqa: E402,F401
