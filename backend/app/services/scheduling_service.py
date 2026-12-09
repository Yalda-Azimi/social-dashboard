"""Deterministic appointment scheduling engine.

Key rules enforced here:
* slots are generated from availability duration + interval independently;
* blocked periods and existing active appointments are excluded;
* bookings are serialized per consultant and backed by a partial unique index;
* old appointments are released only after a replacement is confirmed.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.time import (
    combine_local,
    date_range,
    ensure_utc,
    get_zone,
    local_date,
    now_utc,
    overlaps,
)
from app.models import (
    Appointment,
    AppointmentChangeRequest,
    AppointmentEvent,
    AppointmentEventType,
    AppointmentStatus,
    AvailabilityWindow,
    ChangeRequestStatus,
    ConsultantProfile,
    ParentStudentLink,
    Role,
    StudentProfile,
    User,
    utcnow,
)
from app.repositories import scheduling as scheduling_repo
from app.repositories import users as user_repo
from app.services import notification_service, settings_service
from app.services.audit_service import record_audit

MAX_RANGE_DAYS = 62
MAX_SLOTS = 2000


@dataclass(frozen=True)
class Slot:
    starts_at: datetime
    ends_at: datetime
    duration_minutes: int
    timezone: str

    def local_parts(self) -> tuple[str, str]:
        zone = get_zone(self.timezone)
        return (
            self.starts_at.astimezone(zone).strftime("%Y-%m-%dT%H:%M"),
            self.ends_at.astimezone(zone).strftime("%Y-%m-%dT%H:%M"),
        )

    def as_dict(self) -> dict:
        local_start, local_end = self.local_parts()
        return {
            "starts_at": ensure_utc(self.starts_at),
            "ends_at": ensure_utc(self.ends_at),
            "local_start": local_start,
            "local_end": local_end,
            "timezone": self.timezone,
            "duration_minutes": self.duration_minutes,
            "available": True,
        }

    def as_error_payload(self) -> dict:
        payload = self.as_dict()
        payload["starts_at"] = ensure_utc(self.starts_at).isoformat()
        payload["ends_at"] = ensure_utc(self.ends_at).isoformat()
        return payload


def _consultant_profile(db: Session, consultant_id: uuid.UUID) -> ConsultantProfile:
    profile = db.get(ConsultantProfile, consultant_id)
    if profile is None:
        raise NotFoundError("Consultant profile not found.")
    return profile


def consultant_for_student(db: Session, student_id: uuid.UUID) -> User:
    profile = db.get(StudentProfile, student_id)
    if profile is None or profile.consultant_id is None:
        raise ValidationError("No consultant is assigned to this student.")
    consultant = db.get(User, profile.consultant_id)
    if consultant is None or not consultant.is_active:
        raise ValidationError("The assigned consultant is not available.")
    return consultant


def _window_applies(window: AvailabilityWindow, day: date) -> bool:
    if not window.is_active:
        return False
    if window.specific_date is not None:
        return window.specific_date == day
    if window.weekday != day.weekday():
        return False
    if window.effective_from and day < window.effective_from:
        return False
    if window.effective_to and day > window.effective_to:
        return False
    return True


def _windows_for_day(windows: list[AvailabilityWindow], day: date) -> list[AvailabilityWindow]:
    specific = [w for w in windows if w.specific_date == day and w.is_active]
    if specific:
        return specific
    return [_w for _w in windows if _w.specific_date is None and _window_applies(_w, day)]


def _candidate_times(
    window: AvailabilityWindow, duration_minutes: int | None
) -> list[tuple[int, int]]:
    start_minutes = window.start_time.hour * 60 + window.start_time.minute
    end_minutes = window.end_time.hour * 60 + window.end_time.minute
    duration = duration_minutes or window.appointment_duration_minutes
    step = window.interval_minutes
    if step < 5:
        return []
    times: list[tuple[int, int]] = []
    current = start_minutes
    guard = 0
    while current + duration <= end_minutes and guard < MAX_SLOTS:
        times.append((current // 60, current % 60))
        current += step
        guard += 1
    return times


def generate_slots(
    db: Session,
    consultant_id: uuid.UUID,
    start_date: date,
    end_date: date,
    *,
    duration_override: int | None = None,
    exclude_appointment_id: uuid.UUID | None = None,
    enforce_lead: bool = True,
    now: datetime | None = None,
) -> list[Slot]:
    if end_date < start_date:
        raise ValidationError("The end date must not be before the start date.")
    if (end_date - start_date).days > MAX_RANGE_DAYS:
        raise ValidationError(f"Date range cannot exceed {MAX_RANGE_DAYS} days.")

    profile = _consultant_profile(db, consultant_id)
    windows = scheduling_repo.availability_windows(db, consultant_id, active_only=True)
    if not windows:
        return []

    zone_name = profile.timezone
    range_start = combine_local(start_date, time(0, 0), zone_name)
    range_end = combine_local(end_date + timedelta(days=1), time(0, 0), zone_name)
    blocked = scheduling_repo.blocked_periods(db, consultant_id, range_start, range_end)
    appointments = scheduling_repo.appointments_in_range(
        db, consultant_id, range_start, range_end
    )
    if exclude_appointment_id:
        appointments = [a for a in appointments if a.id != exclude_appointment_id]

    current_now = ensure_utc(now or now_utc())
    platform_lead = int(settings_service.get_value(db, "minimum_booking_lead_minutes") or 0)
    lead_minutes = max(profile.minimum_booking_lead_minutes, platform_lead)
    earliest = current_now + timedelta(minutes=lead_minutes)

    results: dict[datetime, Slot] = {}
    for day in date_range(start_date, end_date):
        for window in _windows_for_day(windows, day):
            duration = duration_override or window.appointment_duration_minutes
            if duration <= 0:
                continue
            tz_name = window.timezone or zone_name
            for hour, minute in _candidate_times(window, duration):
                starts_at = combine_local(day, time(hour, minute), tz_name)
                ends_at = starts_at + timedelta(minutes=duration)
                if enforce_lead and starts_at < earliest:
                    continue
                if any(overlaps(starts_at, ends_at, b.starts_at, b.ends_at) for b in blocked):
                    continue
                if any(
                    overlaps(starts_at, ends_at, appointment.starts_at, appointment.ends_at)
                    for appointment in appointments
                ):
                    continue
                if starts_at not in results:
                    results[starts_at] = Slot(starts_at, ends_at, duration, tz_name)
                if len(results) >= MAX_SLOTS:
                    break
            if len(results) >= MAX_SLOTS:
                break
        if len(results) >= MAX_SLOTS:
            break
    return sorted(results.values(), key=lambda item: item.starts_at)


def slots_for_dates(
    db: Session,
    consultant_id: uuid.UUID,
    start_date: date,
    end_date: date,
    *,
    duration_override: int | None = None,
    exclude_appointment_id: uuid.UUID | None = None,
    limit: int | None = 200,
) -> list[Slot]:
    slots = generate_slots(
        db,
        consultant_id,
        start_date,
        end_date,
        duration_override=duration_override,
        exclude_appointment_id=exclude_appointment_id,
    )
    return slots[:limit] if limit else slots


def _find_generated_slot(
    db: Session,
    consultant_id: uuid.UUID,
    starts_at: datetime,
    *,
    duration_override: int | None = None,
    exclude_appointment_id: uuid.UUID | None = None,
) -> Slot | None:
    starts_at = ensure_utc(starts_at)
    profile = _consultant_profile(db, consultant_id)
    day = local_date(starts_at, profile.timezone)
    slots = generate_slots(
        db,
        consultant_id,
        day - timedelta(days=1),
        day + timedelta(days=1),
        duration_override=duration_override,
        exclude_appointment_id=exclude_appointment_id,
    )
    return next((slot for slot in slots if slot.starts_at == starts_at), None)


def _alternatives(
    db: Session,
    consultant_id: uuid.UUID,
    *,
    duration_override: int | None = None,
    exclude_appointment_id: uuid.UUID | None = None,
    exclude_starts_at: datetime | None = None,
    limit: int = 5,
) -> list[dict]:
    profile = _consultant_profile(db, consultant_id)
    today = local_date(now_utc(), profile.timezone)
    slots = generate_slots(
        db,
        consultant_id,
        today,
        today + timedelta(days=14),
        duration_override=duration_override,
        exclude_appointment_id=exclude_appointment_id,
    )
    if exclude_starts_at is not None:
        excluded = ensure_utc(exclude_starts_at)
        slots = [slot for slot in slots if ensure_utc(slot.starts_at) != excluded]
    return [slot.as_error_payload() for slot in slots[:limit]]


def _unavailable(message: str, alternatives: list[dict]) -> ConflictError:
    return ConflictError(message, code="slot_unavailable", details={"alternatives": alternatives})


def book_appointment(
    db: Session,
    *,
    student: User,
    starts_at: datetime,
    reason: str | None = None,
    request=None,
) -> Appointment:
    if student.role != Role.STUDENT:
        raise ForbiddenError("Only students can book their own appointments.")
    consultant = consultant_for_student(db, student.id)
    starts_at = ensure_utc(starts_at)
    if starts_at <= now_utc():
        raise ValidationError("Appointments must be booked for a future time.")

    scheduling_repo.lock_consultant(db, consultant.id)
    slot = _find_generated_slot(db, consultant.id, starts_at)
    if slot is None:
        raise _unavailable(
            "That time is no longer available. Please choose another slot.",
            _alternatives(db, consultant.id),
        )

    appointment = Appointment(
        consultant_id=consultant.id,
        student_id=student.id,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        duration_minutes=slot.duration_minutes,
        status=AppointmentStatus.PENDING,
        reason=reason,
        source="student_request",
        created_by=student.id,
    )
    db.add(appointment)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise _unavailable(
            "Another student just reserved this slot. Please choose another time.",
            _alternatives(db, consultant.id),
        ) from exc

    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CREATED,
            actor_id=student.id,
            details={"status": AppointmentStatus.PENDING.value},
        )
    )
    notification_service.notify(
        db,
        user_id=consultant.id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CREATED,
        title="New appointment request",
        body=f"{student.full_name} requested an appointment.",
        data={"appointment_id": str(appointment.id)},
    )
    notification_service.notify(
        db,
        user_id=student.id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CREATED,
        title="Appointment request sent",
        body="Your appointment request is awaiting confirmation.",
        data={"appointment_id": str(appointment.id)},
    )
    record_audit(
        db,
        actor=student,
        action="appointment.booked",
        entity_type="appointment",
        entity_id=appointment.id,
        details={"starts_at": slot.starts_at.isoformat()},
        request=request,
    )
    db.commit()
    return scheduling_repo.appointment(db, appointment.id) or appointment


def create_manual_appointment(
    db: Session,
    *,
    consultant: User,
    student_id: uuid.UUID,
    starts_at: datetime,
    duration_minutes: int | None = None,
    reason: str | None = None,
    consultant_notes: str | None = None,
    status: AppointmentStatus = AppointmentStatus.CONFIRMED,
    request=None,
) -> Appointment:
    student = db.get(User, student_id)
    if student is None or student.role != Role.STUDENT:
        raise NotFoundError("Student not found.")
    profile = db.get(StudentProfile, student_id)
    if profile is None or profile.consultant_id != consultant.id:
        raise ForbiddenError("This student is not assigned to you.")

    profile_consultant = _consultant_profile(db, consultant.id)
    duration = duration_minutes or profile_consultant.appointment_duration_minutes
    starts_at = ensure_utc(starts_at)
    ends_at = starts_at + timedelta(minutes=duration)

    scheduling_repo.lock_consultant(db, consultant.id)
    if scheduling_repo.overlapping_appointments(
        db, consultant.id, starts_at, ends_at
    ):
        raise ConflictError("This time overlaps another appointment.", code="appointment_overlap")
    if scheduling_repo.blocked_periods(db, consultant.id, starts_at, ends_at):
        raise ConflictError("This time falls inside a blocked period.", code="time_blocked")

    zone_name = profile_consultant.timezone
    day = local_date(starts_at, zone_name)
    windows = scheduling_repo.availability_windows(db, consultant.id, active_only=True)
    day_windows = _windows_for_day(windows, day)
    within_window = False
    for window in day_windows:
        window_tz = window.timezone or zone_name
        local_start = starts_at.astimezone(get_zone(window_tz))
        local_end = ends_at.astimezone(get_zone(window_tz))
        if (
            local_start.date() == day
            and local_end.date() == day
            and local_start.time() >= window.start_time
            and local_end.time() <= window.end_time
        ):
            within_window = True
            break
    if not within_window:
        raise ValidationError("The appointment must fit inside a configured availability window.")

    appointment = Appointment(
        consultant_id=consultant.id,
        student_id=student.id,
        starts_at=starts_at,
        ends_at=ends_at,
        duration_minutes=duration,
        status=status,
        reason=reason,
        consultant_notes=consultant_notes,
        source="consultant",
        created_by=consultant.id,
    )
    db.add(appointment)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("Another appointment already occupies this slot.") from exc
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CREATED,
            actor_id=consultant.id,
            details={"status": status.value, "source": "consultant"},
        )
    )
    notification_service.notify(
        db,
        user_id=student.id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CONFIRMED
        if status == AppointmentStatus.CONFIRMED
        else notification_service.NotificationType.APPOINTMENT_CREATED,
        title="Appointment scheduled",
        body="Your consultant scheduled an appointment for you.",
        data={"appointment_id": str(appointment.id)},
    )
    if status == AppointmentStatus.CONFIRMED:
        notification_service.notify_parents_of_student(
            db,
            student.id,
            notification_type=notification_service.NotificationType.APPOINTMENT_CONFIRMED,
            title="Upcoming appointment",
            body=f"An appointment for {student.full_name} has been confirmed.",
            data={"appointment_id": str(appointment.id)},
        )
    record_audit(
        db,
        actor=consultant,
        action="appointment.created_by_consultant",
        entity_type="appointment",
        entity_id=appointment.id,
        details={"starts_at": starts_at.isoformat()},
        request=request,
    )
    db.commit()
    return scheduling_repo.appointment(db, appointment.id) or appointment


def confirm_appointment(db: Session, appointment: Appointment, actor: User, request=None) -> Appointment:
    if appointment.status == AppointmentStatus.CANCELLED:
        raise ConflictError("A cancelled appointment cannot be confirmed.")
    if appointment.status == AppointmentStatus.CHANGE_REQUESTED:
        raise ConflictError("Resolve the pending change request first.")
    if appointment.status != AppointmentStatus.PENDING:
        return appointment
    appointment.status = AppointmentStatus.CONFIRMED
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CONFIRMED,
            actor_id=actor.id,
            details={},
        )
    )
    notification_service.notify(
        db,
        user_id=appointment.student_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CONFIRMED,
        title="Appointment confirmed",
        body="Your appointment has been confirmed.",
        data={"appointment_id": str(appointment.id)},
    )
    notification_service.notify_parents_of_student(
        db,
        appointment.student_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CONFIRMED,
        title="Appointment confirmed",
        body="A confirmed appointment is now on the calendar.",
        data={"appointment_id": str(appointment.id)},
    )
    record_audit(
        db,
        actor=actor,
        action="appointment.confirmed",
        entity_type="appointment",
        entity_id=appointment.id,
        request=request,
    )
    db.commit()
    return appointment


def _student_cutoff_hours(db: Session) -> int:
    try:
        return int(settings_service.get_value(db, "student_cancel_cutoff_hours"))
    except (TypeError, ValueError):
        return 12


def cancel_appointment(
    db: Session,
    *,
    appointment: Appointment,
    actor: User,
    reason: str | None = None,
    request=None,
) -> Appointment:
    if appointment.status in (
        AppointmentStatus.CANCELLED,
        AppointmentStatus.COMPLETED,
        AppointmentStatus.NO_SHOW,
    ):
        raise ConflictError("This appointment can no longer be cancelled.")
    if actor.role == Role.STUDENT:
        if appointment.student_id != actor.id:
            raise ForbiddenError("You can only cancel your own appointments.")
        cutoff = _student_cutoff_hours(db)
        if ensure_utc(appointment.starts_at) - now_utc() < timedelta(hours=cutoff):
            raise ConflictError(
                f"Appointments must be cancelled at least {cutoff} hours in advance.",
                code="cancellation_window_closed",
            )

    appointment.status = AppointmentStatus.CANCELLED
    appointment.cancelled_at = utcnow()
    appointment.cancelled_by = actor.id
    appointment.cancellation_reason = reason
    pending = scheduling_repo.pending_change_request_for(db, appointment.id)
    if pending is not None:
        pending.status = ChangeRequestStatus.CANCELLED
        pending.resolved_at = utcnow()
        pending.resolved_by = actor.id
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CANCELLED,
            actor_id=actor.id,
            details={"reason": reason},
        )
    )
    if actor.role == Role.STUDENT:
        notification_service.notify(
            db,
            user_id=appointment.consultant_id,
            notification_type=notification_service.NotificationType.APPOINTMENT_CANCELLED,
            title="Appointment cancelled by student",
            body="A student cancelled an appointment.",
            data={"appointment_id": str(appointment.id)},
        )
    else:
        notification_service.notify(
            db,
            user_id=appointment.student_id,
            notification_type=notification_service.NotificationType.APPOINTMENT_CANCELLED,
            title="Appointment cancelled",
            body="Your consultant cancelled an appointment." + (f" Reason: {reason}" if reason else ""),
            data={"appointment_id": str(appointment.id)},
        )
    notification_service.notify_parents_of_student(
        db,
        appointment.student_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CANCELLED,
        title="Appointment cancelled",
        body="An appointment has been cancelled.",
        data={"appointment_id": str(appointment.id)},
    )
    record_audit(
        db,
        actor=actor,
        action="appointment.cancelled",
        entity_type="appointment",
        entity_id=appointment.id,
        details={"reason": reason},
        request=request,
    )
    db.commit()
    return appointment


def update_appointment_status(
    db: Session,
    *,
    appointment: Appointment,
    actor: User,
    target_status: AppointmentStatus,
    consultant_notes: str | None = None,
    reason: str | None = None,
    request=None,
) -> Appointment:
    if actor.role not in (Role.CONSULTANT, Role.ADMIN):
        raise ForbiddenError("Only consultants can update appointment status.")
    if target_status == AppointmentStatus.CANCELLED:
        return cancel_appointment(db, appointment=appointment, actor=actor, reason=reason, request=request)
    if appointment.status == AppointmentStatus.CANCELLED:
        raise ConflictError("A cancelled appointment cannot be updated.")
    appointment.status = target_status
    if consultant_notes is not None:
        appointment.consultant_notes = consultant_notes
    event_type = {
        AppointmentStatus.CONFIRMED: AppointmentEventType.CONFIRMED,
        AppointmentStatus.COMPLETED: AppointmentEventType.COMPLETED,
        AppointmentStatus.NO_SHOW: AppointmentEventType.NO_SHOW,
    }.get(target_status)
    if event_type:
        db.add(
            AppointmentEvent(
                appointment_id=appointment.id,
                event_type=event_type,
                actor_id=actor.id,
                details={},
            )
        )
    record_audit(
        db,
        actor=actor,
        action=f"appointment.{target_status.value}",
        entity_type="appointment",
        entity_id=appointment.id,
        request=request,
    )
    db.commit()
    return appointment


def reschedule_appointment(
    db: Session,
    *,
    appointment: Appointment,
    actor: User,
    new_starts_at: datetime,
    reason: str | None = None,
    notify: bool = True,
    request=None,
) -> Appointment:
    if appointment.status in (
        AppointmentStatus.CANCELLED,
        AppointmentStatus.COMPLETED,
        AppointmentStatus.NO_SHOW,
    ):
        raise ConflictError("This appointment can no longer be rescheduled.")
    if actor.role == Role.STUDENT and appointment.student_id != actor.id:
        raise ForbiddenError("You can only reschedule your own appointments.")

    scheduling_repo.lock_consultant(db, appointment.consultant_id)
    new_starts_at = ensure_utc(new_starts_at)
    if new_starts_at == ensure_utc(appointment.starts_at):
        raise ValidationError("The new time must differ from the current time.")
    slot = _find_generated_slot(
        db,
        appointment.consultant_id,
        new_starts_at,
        duration_override=appointment.duration_minutes,
        exclude_appointment_id=appointment.id,
    )
    if slot is None:
        raise _unavailable(
            "The requested time is not available.",
            _alternatives(
                db,
                appointment.consultant_id,
                duration_override=appointment.duration_minutes,
                exclude_appointment_id=appointment.id,
                exclude_starts_at=appointment.starts_at,
            ),
        )
    old_start = ensure_utc(appointment.starts_at)
    appointment.starts_at = slot.starts_at
    appointment.ends_at = slot.ends_at
    appointment.duration_minutes = slot.duration_minutes
    if appointment.status == AppointmentStatus.PENDING:
        appointment.status = AppointmentStatus.CONFIRMED
    elif appointment.status == AppointmentStatus.CHANGE_REQUESTED:
        pending = scheduling_repo.pending_change_request_for(db, appointment.id)
        if pending:
            pending.status = ChangeRequestStatus.REJECTED
            pending.resolved_at = utcnow()
            pending.resolved_by = actor.id
            pending.consultant_note = "Rescheduled directly by the consultant."
        appointment.status = AppointmentStatus.CONFIRMED
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.RESCHEDULED,
            actor_id=actor.id,
            details={"old_starts_at": old_start.isoformat(), "new_starts_at": slot.starts_at.isoformat()},
        )
    )
    if notify:
        notification_service.notify(
            db,
            user_id=appointment.student_id,
            notification_type=notification_service.NotificationType.APPOINTMENT_RESCHEDULED,
            title="Appointment rescheduled",
            body="An appointment has been moved to a new time.",
            data={"appointment_id": str(appointment.id)},
        )
        notification_service.notify_parents_of_student(
            db,
            appointment.student_id,
            notification_type=notification_service.NotificationType.APPOINTMENT_RESCHEDULED,
            title="Appointment rescheduled",
            body="An appointment has been moved to a new time.",
            data={"appointment_id": str(appointment.id)},
        )
    record_audit(
        db,
        actor=actor,
        action="appointment.rescheduled",
        entity_type="appointment",
        entity_id=appointment.id,
        details={"old": old_start.isoformat(), "new": slot.starts_at.isoformat(), "reason": reason},
        request=request,
    )
    db.commit()
    return appointment


# ---------------------------------------------------------------------------
# Change requests
# ---------------------------------------------------------------------------


def request_change(
    db: Session,
    *,
    student: User,
    appointment: Appointment,
    preferred_starts_at: datetime | None,
    note: str | None,
    request=None,
) -> AppointmentChangeRequest:
    if appointment.student_id != student.id:
        raise ForbiddenError("You can only change your own appointments.")
    if not bool(settings_service.get_value(db, "allow_student_reschedule")):
        raise ForbiddenError("Appointment changes are currently disabled.")
    if appointment.status not in (AppointmentStatus.PENDING, AppointmentStatus.CONFIRMED):
        raise ConflictError("This appointment cannot be changed.")
    cutoff = _student_cutoff_hours(db)
    if ensure_utc(appointment.starts_at) - now_utc() < timedelta(hours=cutoff):
        raise ConflictError(
            f"Changes must be requested at least {cutoff} hours before the appointment.",
            code="change_window_closed",
        )
    if scheduling_repo.pending_change_request_for(db, appointment.id):
        raise ConflictError("A change request is already pending for this appointment.")

    preferred = ensure_utc(preferred_starts_at) if preferred_starts_at else None
    if preferred:
        if preferred == ensure_utc(appointment.starts_at):
            raise ValidationError("Choose a different time from the current appointment.")
        slot = _find_generated_slot(
            db,
            appointment.consultant_id,
            preferred,
            duration_override=appointment.duration_minutes,
            exclude_appointment_id=appointment.id,
        )
        if slot is None:
            raise _unavailable(
                "The preferred time is unavailable. Please select an alternative.",
                _alternatives(
                    db,
                    appointment.consultant_id,
                    duration_override=appointment.duration_minutes,
                    exclude_appointment_id=appointment.id,
                    exclude_starts_at=appointment.starts_at,
                ),
            )

    previous_status = appointment.status
    change = AppointmentChangeRequest(
        appointment_id=appointment.id,
        requested_by=student.id,
        preferred_starts_at=preferred,
        status=ChangeRequestStatus.PENDING,
        previous_status=previous_status,
        student_note=note,
    )
    db.add(change)
    appointment.status = AppointmentStatus.CHANGE_REQUESTED
    db.flush()
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CHANGE_REQUESTED,
            actor_id=student.id,
            details={
                "change_request_id": str(change.id),
                "preferred_starts_at": preferred.isoformat() if preferred else None,
            },
        )
    )
    notification_service.notify(
        db,
        user_id=appointment.consultant_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CHANGE_REQUESTED,
        title="Appointment change requested",
        body=f"{student.full_name} requested a different appointment time.",
        data={"appointment_id": str(appointment.id), "change_request_id": str(change.id)},
    )
    record_audit(
        db,
        actor=student,
        action="appointment.change_requested",
        entity_type="appointment_change_request",
        entity_id=change.id,
        details={"appointment_id": str(appointment.id)},
        request=request,
    )
    db.commit()
    return change


def change_options(
    db: Session,
    appointment: Appointment,
    *,
    days: int = 14,
    limit: int = 100,
) -> list[Slot]:
    profile = _consultant_profile(db, appointment.consultant_id)
    today = local_date(now_utc(), profile.timezone)
    current_start = ensure_utc(appointment.starts_at)
    slots = generate_slots(
        db,
        appointment.consultant_id,
        today,
        today + timedelta(days=max(1, min(days, MAX_RANGE_DAYS))),
        duration_override=appointment.duration_minutes,
        exclude_appointment_id=appointment.id,
    )
    return [
        slot for slot in slots if ensure_utc(slot.starts_at) != current_start
    ][:limit]


def cancel_change_request(
    db: Session,
    *,
    change: AppointmentChangeRequest,
    student: User,
    request=None,
) -> AppointmentChangeRequest:
    appointment = db.get(Appointment, change.appointment_id)
    if appointment is None:
        raise NotFoundError("Appointment not found.")
    if change.requested_by != student.id:
        raise ForbiddenError("You can only cancel your own change requests.")
    if change.status != ChangeRequestStatus.PENDING:
        raise ConflictError("This change request is no longer pending.")
    change.status = ChangeRequestStatus.CANCELLED
    change.resolved_at = utcnow()
    change.resolved_by = student.id
    if appointment.status == AppointmentStatus.CHANGE_REQUESTED:
        appointment.status = change.previous_status
    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CANCELLED,
            actor_id=student.id,
            details={"change_request_id": str(change.id), "scope": "change_request"},
        )
    )
    notification_service.notify(
        db,
        user_id=appointment.consultant_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_CHANGE_REQUESTED,
        title="Change request withdrawn",
        body="A student withdrew an appointment change request.",
        data={"appointment_id": str(appointment.id)},
    )
    record_audit(
        db,
        actor=student,
        action="appointment.change_cancelled",
        entity_type="appointment_change_request",
        entity_id=change.id,
        request=request,
    )
    db.commit()
    return change


def decide_change_request(
    db: Session,
    *,
    change: AppointmentChangeRequest,
    actor: User,
    approve: bool,
    new_starts_at: datetime | None = None,
    consultant_note: str | None = None,
    request=None,
) -> Appointment | AppointmentChangeRequest:
    appointment = db.get(Appointment, change.appointment_id)
    if appointment is None:
        raise NotFoundError("Appointment not found.")
    if actor.role not in (Role.CONSULTANT, Role.ADMIN) or (
        actor.role == Role.CONSULTANT and appointment.consultant_id != actor.id
    ):
        raise ForbiddenError("You cannot decide this change request.")
    if change.status != ChangeRequestStatus.PENDING:
        raise ConflictError("This change request has already been resolved.")

    if not approve:
        change.status = ChangeRequestStatus.REJECTED
        change.resolved_at = utcnow()
        change.resolved_by = actor.id
        change.consultant_note = consultant_note
        if appointment.status == AppointmentStatus.CHANGE_REQUESTED:
            appointment.status = change.previous_status
        db.add(
            AppointmentEvent(
                appointment_id=appointment.id,
                event_type=AppointmentEventType.CHANGE_REJECTED,
                actor_id=actor.id,
                details={"change_request_id": str(change.id), "note": consultant_note},
            )
        )
        notification_service.notify(
            db,
            user_id=change.requested_by,
            notification_type=notification_service.NotificationType.APPOINTMENT_CHANGE_REQUESTED,
            title="Change request declined",
            body="Your consultant declined the appointment change request."
            + (f" Note: {consultant_note}" if consultant_note else ""),
            data={"appointment_id": str(appointment.id), "change_request_id": str(change.id)},
        )
        record_audit(
            db,
            actor=actor,
            action="appointment.change_rejected",
            entity_type="appointment_change_request",
            entity_id=change.id,
            request=request,
        )
        db.commit()
        return change

    target = ensure_utc(new_starts_at) if new_starts_at else (
        ensure_utc(change.preferred_starts_at) if change.preferred_starts_at else None
    )
    if target is None:
        raise ValidationError("Choose a new time before approving the change.")
    if target == ensure_utc(appointment.starts_at):
        raise ValidationError("The new time must differ from the current appointment.")

    scheduling_repo.lock_consultant(db, appointment.consultant_id)
    slot = _find_generated_slot(
        db,
        appointment.consultant_id,
        target,
        duration_override=appointment.duration_minutes,
        exclude_appointment_id=appointment.id,
    )
    if slot is None:
        raise _unavailable(
            "That replacement slot is no longer available.",
            _alternatives(
                db,
                appointment.consultant_id,
                duration_override=appointment.duration_minutes,
                exclude_appointment_id=appointment.id,
                exclude_starts_at=appointment.starts_at,
            ),
        )

    # Create and flush the replacement first; only then release the old slot.
    replacement = Appointment(
        consultant_id=appointment.consultant_id,
        student_id=appointment.student_id,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        duration_minutes=slot.duration_minutes,
        status=AppointmentStatus.CONFIRMED,
        reason=appointment.reason,
        source="reschedule",
        created_by=actor.id,
    )
    db.add(replacement)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise _unavailable(
            "Another booking claimed that slot. Please choose an alternative.",
            _alternatives(
                db,
                appointment.consultant_id,
                duration_override=appointment.duration_minutes,
                exclude_appointment_id=appointment.id,
                exclude_starts_at=appointment.starts_at,
            ),
        ) from exc

    appointment.status = AppointmentStatus.CANCELLED
    appointment.cancelled_at = utcnow()
    appointment.cancelled_by = actor.id
    appointment.cancellation_reason = "Rescheduled to a new appointment."
    change.status = ChangeRequestStatus.APPROVED
    change.resolved_at = utcnow()
    change.resolved_by = actor.id
    change.consultant_note = consultant_note
    change.new_appointment_id = replacement.id

    db.add(
        AppointmentEvent(
            appointment_id=appointment.id,
            event_type=AppointmentEventType.CHANGE_APPROVED,
            actor_id=actor.id,
            details={
                "new_appointment_id": str(replacement.id),
                "new_starts_at": slot.starts_at.isoformat(),
            },
        )
    )
    db.add(
        AppointmentEvent(
            appointment_id=replacement.id,
            event_type=AppointmentEventType.CREATED,
            actor_id=actor.id,
            details={"rescheduled_from": str(appointment.id)},
        )
    )
    notification_service.notify(
        db,
        user_id=appointment.student_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_RESCHEDULED,
        title="Appointment change approved",
        body="Your appointment has been moved to the approved time.",
        data={"appointment_id": str(replacement.id)},
    )
    notification_service.notify_parents_of_student(
        db,
        appointment.student_id,
        notification_type=notification_service.NotificationType.APPOINTMENT_RESCHEDULED,
        title="Appointment rescheduled",
        body="An appointment has been moved to a new time.",
        data={"appointment_id": str(replacement.id)},
    )
    record_audit(
        db,
        actor=actor,
        action="appointment.change_approved",
        entity_type="appointment_change_request",
        entity_id=change.id,
        details={
            "old_appointment_id": str(appointment.id),
            "new_appointment_id": str(replacement.id),
        },
        request=request,
    )
    db.commit()
    return scheduling_repo.appointment(db, replacement.id) or replacement
