"""Consultant availability, blocked periods and bookable slots."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant, require_consultant_or_admin
from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.rate_limit import rate_limit
from app.core.time import local_date, now_utc, overlaps
from app.models import AvailabilityWindow, BlockedPeriod, Role, User
from app.repositories import scheduling as scheduling_repo
from app.repositories import users as user_repo
from app.schemas.common import Message
from app.schemas.scheduling import (
    AvailabilityBatchCreate,
    AvailabilityWindowCreate,
    AvailabilityWindowOut,
    AvailabilityWindowUpdate,
    BlockedPeriodCreate,
    BlockedPeriodOut,
    SlotListResponse,
    SlotOut,
)
from app.services import access_service, scheduling_service
from app.services.audit_service import record_audit

router = APIRouter(prefix="/availability", tags=["Availability"])


def _validate_timezone(name: str) -> None:
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationError("Unknown timezone.") from exc


def _target_consultant(
    db: Session,
    viewer: User,
    consultant_id: uuid.UUID | None = None,
    *,
    write: bool = False,
) -> User:
    if viewer.role == Role.CONSULTANT:
        return viewer
    if viewer.role == Role.ADMIN and not write:
        if consultant_id is None:
            raise ValidationError("consultant_id is required for administrator access.")
        consultant = db.get(User, consultant_id)
        if consultant is None or consultant.role != Role.CONSULTANT:
            raise NotFoundError("Consultant not found.")
        return consultant
    raise ForbiddenError("Only consultants can manage availability.")


@router.get(
    "",
    response_model=list[AvailabilityWindowOut],
    summary="List availability windows",
)
def list_availability(
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    consultant = _target_consultant(db, user, consultant_id)
    return scheduling_repo.availability_windows(db, consultant.id, active_only=False)


@router.post(
    "",
    response_model=list[AvailabilityWindowOut],
    status_code=status.HTTP_201_CREATED,
    summary="Create available working hours",
    dependencies=[Depends(rate_limit("availability_write", 40))],
)
def create_availability(
    payload: AvailabilityBatchCreate,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    created = []
    for window in payload.windows:
        _validate_timezone(window.timezone)
        entity = AvailabilityWindow(**window.model_dump())
        entity.consultant_id = user.id
        db.add(entity)
        created.append(entity)
    record_audit(
        db,
        actor=user,
        action="availability.created",
        entity_type="availability_window",
        details={"count": len(created)},
    )
    db.commit()
    for entity in created:
        db.refresh(entity)
    return created


@router.patch(
    "/{window_id}",
    response_model=AvailabilityWindowOut,
    summary="Update an availability window",
)
def update_availability(
    window_id: uuid.UUID,
    payload: AvailabilityWindowUpdate,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    window = scheduling_repo.availability_window(db, window_id)
    if window is None:
        raise NotFoundError("Availability window not found.")
    if window.consultant_id != user.id:
        raise ForbiddenError("This availability window belongs to another consultant.")
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("timezone"):
        _validate_timezone(updates["timezone"])
    for key, value in updates.items():
        setattr(window, key, value)
    if window.end_time <= window.start_time:
        raise ValidationError("End time must be after start time.")
    window_minutes = (
        window.end_time.hour * 60
        + window.end_time.minute
        - (window.start_time.hour * 60 + window.start_time.minute)
    )
    if window.appointment_duration_minutes > window_minutes:
        raise ValidationError("Appointment duration cannot exceed the availability window.")
    record_audit(
        db,
        actor=user,
        action="availability.updated",
        entity_type="availability_window",
        entity_id=window.id,
        details={"keys": list(updates.keys())},
    )
    db.commit()
    db.refresh(window)
    return window


@router.delete(
    "/{window_id}",
    response_model=Message,
    summary="Delete an availability window",
)
def delete_availability(
    window_id: uuid.UUID,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    window = scheduling_repo.availability_window(db, window_id)
    if window is None:
        raise NotFoundError("Availability window not found.")
    if window.consultant_id != user.id:
        raise ForbiddenError("This availability window belongs to another consultant.")
    record_audit(
        db,
        actor=user,
        action="availability.deleted",
        entity_type="availability_window",
        entity_id=window.id,
        details={
            "weekday": window.weekday,
            "start_time": window.start_time.isoformat(),
            "end_time": window.end_time.isoformat(),
        },
    )
    db.delete(window)
    db.commit()
    return {"message": "Availability window deleted."}


@router.get(
    "/blocked",
    response_model=list[BlockedPeriodOut],
    summary="List blocked periods",
)
def list_blocked(
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    consultant = _target_consultant(db, user, consultant_id)
    return scheduling_repo.all_blocked_periods(db, consultant.id)


@router.post(
    "/blocked",
    response_model=BlockedPeriodOut,
    status_code=status.HTTP_201_CREATED,
    summary="Block a date or time period",
)
def create_blocked(
    payload: BlockedPeriodCreate,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    for existing in scheduling_repo.all_blocked_periods(db, user.id):
        if overlaps(payload.starts_at, payload.ends_at, existing.starts_at, existing.ends_at):
            raise ConflictError("This period overlaps an existing blocked period.")
    appointments = scheduling_repo.appointments_in_range(
        db, user.id, payload.starts_at, payload.ends_at
    )
    if appointments:
        raise ConflictError(
            "Cancel or reschedule the appointments in this period first.",
            code="period_has_appointments",
            details={"appointment_ids": [str(item.id) for item in appointments]},
        )
    entity = BlockedPeriod(
        consultant_id=user.id,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        reason=payload.reason,
        created_by=user.id,
    )
    db.add(entity)
    record_audit(
        db,
        actor=user,
        action="availability.blocked",
        entity_type="blocked_period",
        entity_id=entity.id,
        details={"starts_at": payload.starts_at.isoformat(), "ends_at": payload.ends_at.isoformat()},
    )
    db.commit()
    db.refresh(entity)
    return entity


@router.delete(
    "/blocked/{period_id}",
    response_model=Message,
    summary="Remove a blocked period",
)
def delete_blocked(
    period_id: uuid.UUID,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    entity = db.get(BlockedPeriod, period_id)
    if entity is None:
        raise NotFoundError("Blocked period not found.")
    if entity.consultant_id != user.id:
        raise ForbiddenError("This blocked period belongs to another consultant.")
    record_audit(
        db,
        actor=user,
        action="availability.unblocked",
        entity_type="blocked_period",
        entity_id=entity.id,
    )
    db.delete(entity)
    db.commit()
    return {"message": "Blocked period removed."}


@router.get(
    "/slots",
    response_model=SlotListResponse,
    summary="Generate bookable slots for a consultant",
)
def list_slots(
    from_date: date | None = None,
    to_date: date | None = None,
    student_id: uuid.UUID | None = None,
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.STUDENT:
        consultant = scheduling_service.consultant_for_student(db, user.id)
    elif user.role == Role.CONSULTANT:
        consultant = user
        if student_id is not None:
            access_service.assert_consultant_owns_student(db, user, student_id)
    elif user.role == Role.PARENT:
        if student_id is None:
            raise ValidationError("student_id is required.")
        access_service.assert_student_access(db, user, student_id)
        consultant = scheduling_service.consultant_for_student(db, student_id)
    elif user.role == Role.ADMIN:
        if consultant_id is None:
            raise ValidationError("consultant_id is required for administrators.")
        consultant = db.get(User, consultant_id)
        if consultant is None or consultant.role != Role.CONSULTANT:
            raise NotFoundError("Consultant not found.")
    else:
        raise ForbiddenError("This role cannot view appointment slots.")

    profile = consultant.consultant_profile
    tz = profile.timezone if profile else "Asia/Tehran"
    start = from_date or local_date(now_utc(), tz)
    end = to_date or start + timedelta(days=14)
    if end < start:
        raise ValidationError("to_date must not be before from_date.")
    slots = scheduling_service.slots_for_dates(
        db, consultant.id, start, end, limit=500
    )
    return {
        "consultant_id": consultant.id,
        "timezone": tz,
        "from_date": start,
        "to_date": end,
        "slots": [SlotOut.model_validate(slot.as_dict()) for slot in slots],
    }
