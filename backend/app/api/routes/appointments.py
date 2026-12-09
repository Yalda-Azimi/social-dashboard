"""Appointment booking, management and change-request actions."""
from __future__ import annotations

import uuid
from datetime import date, time, timedelta

from fastapi import APIRouter, Depends, Query, status as http_status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import (
    get_current_user,
    require_consultant,
    require_consultant_or_admin,
    require_student,
)
from app.core.errors import ForbiddenError, NotFoundError, ValidationError
from app.core.rate_limit import rate_limit
from app.core.time import combine_local
from app.models import Appointment, AppointmentStatus, Role, User
from app.repositories import scheduling as scheduling_repo
from app.schemas.scheduling import (
    AppointmentCancel,
    AppointmentCreate,
    AppointmentDetail,
    AppointmentListResponse,
    AppointmentOut,
    AppointmentReschedule,
    AppointmentStatusUpdate,
    ChangeOptionsResponse,
    ChangeRequestCreate,
    ChangeRequestOut,
    ConsultantAppointmentCreate,
    SlotOut,
)
from app.services import (
    access_service,
    scheduling_service,
    serializers,
    settings_service,
)

router = APIRouter(prefix="/appointments", tags=["Appointments"])


def _get_appointment(db: Session, appointment_id: uuid.UUID) -> Appointment:
    appointment = scheduling_repo.appointment(db, appointment_id)
    if appointment is None:
        raise NotFoundError("Appointment not found.")
    return appointment


def _date_range(db: Session, from_date: date | None, to_date: date | None):
    tz = settings_service.reporting_timezone(db)
    start = combine_local(from_date, time(0, 0), tz) if from_date else None
    end = combine_local(to_date + timedelta(days=1), time(0, 0), tz) if to_date else None
    return start, end


@router.get("", response_model=AppointmentListResponse, summary="List appointments")
def list_appointments(
    statuses: list[AppointmentStatus] | None = Query(default=None, alias="status"),
    from_date: date | None = None,
    to_date: date | None = None,
    student_id: uuid.UUID | None = None,
    consultant_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    start, end = _date_range(db, from_date, to_date)
    if user.role == Role.CONSULTANT:
        if student_id:
            access_service.assert_consultant_owns_student(db, user, student_id)
        items, total = scheduling_repo.list_appointments(
            db,
            consultant_id=user.id,
            student_id=student_id,
            statuses=statuses,
            start=start,
            end=end,
            page=page,
            page_size=page_size,
        )
    elif user.role == Role.STUDENT:
        if student_id and student_id != user.id:
            raise ForbiddenError("You can only view your own appointments.")
        items, total = scheduling_repo.list_appointments(
            db,
            student_id=user.id,
            statuses=statuses,
            start=start,
            end=end,
            page=page,
            page_size=page_size,
        )
    elif user.role == Role.PARENT:
        child_ids = access_service.parent_children_ids(db, user.id)
        if student_id:
            if student_id not in child_ids:
                raise ForbiddenError("This student is not linked to your account.")
            target_ids = [student_id]
        else:
            target_ids = list(child_ids)
        collected: list[Appointment] = []
        for child_id in target_ids:
            child_items, _ = scheduling_repo.list_appointments(
                db,
                student_id=child_id,
                statuses=statuses,
                start=start,
                end=end,
                page=1,
                page_size=200,
            )
            collected.extend(child_items)
        collected.sort(key=lambda item: item.starts_at, reverse=True)
        total = len(collected)
        items = collected[(page - 1) * page_size : page * page_size]
    elif user.role == Role.ADMIN:
        items, total = scheduling_repo.list_appointments(
            db,
            consultant_id=consultant_id,
            student_id=student_id,
            statuses=statuses,
            start=start,
            end=end,
            page=page,
            page_size=page_size,
        )
    else:
        raise ForbiddenError("This role cannot view appointments.")
    return {
        "items": [serializers.appointment_payload(db, item, viewer=user) for item in items],
        "total": total,
    }


@router.get("/{appointment_id}", response_model=AppointmentDetail, summary="Appointment detail")
def get_appointment(
    appointment_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appointment = _get_appointment(db, appointment_id)
    access_service.assert_appointment_access(db, user, appointment)
    return serializers.appointment_detail_payload(db, appointment, user)


@router.post(
    "/book",
    response_model=AppointmentDetail,
    status_code=http_status.HTTP_201_CREATED,
    summary="Book an appointment (student)",
    dependencies=[Depends(rate_limit("booking", 20))],
)
def book_appointment(
    payload: AppointmentCreate,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    appointment = scheduling_service.book_appointment(
        db,
        student=user,
        starts_at=payload.starts_at,
        reason=payload.reason,
        request=None,
    )
    return serializers.appointment_detail_payload(db, appointment, user)


@router.post(
    "",
    response_model=AppointmentDetail,
    status_code=http_status.HTTP_201_CREATED,
    summary="Create an appointment manually (consultant)",
)
def create_appointment(
    payload: ConsultantAppointmentCreate,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    appointment = scheduling_service.create_manual_appointment(
        db,
        consultant=user,
        student_id=payload.student_id,
        starts_at=payload.starts_at,
        duration_minutes=payload.duration_minutes,
        reason=payload.reason,
        consultant_notes=payload.consultant_notes,
        status=payload.status,
    )
    return serializers.appointment_detail_payload(db, appointment, user)


@router.patch(
    "/{appointment_id}/reschedule",
    response_model=AppointmentDetail,
    summary="Move an appointment to another available slot",
)
def reschedule_appointment(
    appointment_id: uuid.UUID,
    payload: AppointmentReschedule,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    appointment = _get_appointment(db, appointment_id)
    access_service.assert_appointment_access(db, user, appointment)
    updated = scheduling_service.reschedule_appointment(
        db,
        appointment=appointment,
        actor=user,
        new_starts_at=payload.new_starts_at,
        reason=payload.reason,
        notify=payload.notify,
    )
    refreshed = _get_appointment(db, updated.id)
    return serializers.appointment_detail_payload(db, refreshed, user)


@router.post(
    "/{appointment_id}/cancel",
    response_model=AppointmentOut,
    summary="Cancel an appointment",
)
def cancel_appointment(
    appointment_id: uuid.UUID,
    payload: AppointmentCancel,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.PARENT:
        raise ForbiddenError("Parents cannot cancel appointments.")
    appointment = _get_appointment(db, appointment_id)
    access_service.assert_appointment_access(db, user, appointment)
    updated = scheduling_service.cancel_appointment(
        db, appointment=appointment, actor=user, reason=payload.reason
    )
    return serializers.appointment_payload(db, updated, viewer=user)


@router.patch(
    "/{appointment_id}/status",
    response_model=AppointmentOut,
    summary="Confirm, complete or mark an appointment as no-show",
)
def update_status(
    appointment_id: uuid.UUID,
    payload: AppointmentStatusUpdate,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    appointment = _get_appointment(db, appointment_id)
    access_service.assert_appointment_access(db, user, appointment)
    updated = scheduling_service.update_appointment_status(
        db,
        appointment=appointment,
        actor=user,
        target_status=payload.status,
        consultant_notes=payload.consultant_notes,
        reason=payload.reason,
    )
    return serializers.appointment_payload(db, updated, viewer=user)


@router.get(
    "/{appointment_id}/change-options",
    response_model=ChangeOptionsResponse,
    summary="Get valid replacement slots for an appointment",
)
def change_options(
    appointment_id: uuid.UUID,
    days: int = Query(14, ge=1, le=62),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appointment = _get_appointment(db, appointment_id)
    access_service.assert_appointment_access(db, user, appointment)
    if user.role == Role.PARENT:
        raise ForbiddenError("Parents cannot request appointment changes.")
    if user.role == Role.STUDENT and appointment.student_id != user.id:
        raise ForbiddenError("You can only change your own appointments.")
    profile = db.get(User, appointment.consultant_id).consultant_profile
    options = scheduling_service.change_options(db, appointment, days=days)
    return {
        "appointment_id": appointment.id,
        "current_starts_at": appointment.starts_at,
        "timezone": profile.timezone if profile else "Asia/Tehran",
        "options": [SlotOut.model_validate(slot.as_dict()) for slot in options],
    }


@router.post(
    "/{appointment_id}/change-request",
    response_model=ChangeRequestOut,
    status_code=http_status.HTTP_201_CREATED,
    summary="Request a different appointment time (student)",
    dependencies=[Depends(rate_limit("change_request", 20))],
)
def request_change(
    appointment_id: uuid.UUID,
    payload: ChangeRequestCreate,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    appointment = _get_appointment(db, appointment_id)
    change = scheduling_service.request_change(
        db,
        student=user,
        appointment=appointment,
        preferred_starts_at=payload.preferred_starts_at,
        note=payload.note,
    )
    return serializers.change_request_payload(db, change)
