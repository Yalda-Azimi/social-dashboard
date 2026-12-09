"""Appointment change request approval workflow."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant_or_admin, require_student
from app.core.errors import ForbiddenError, NotFoundError
from app.models import Appointment, AppointmentChangeRequest, ChangeRequestStatus, Role, User
from app.repositories import scheduling as scheduling_repo
from app.schemas.scheduling import (
    AppointmentOut,
    ChangeRequestDecision,
    ChangeRequestListResponse,
    ChangeRequestOut,
)
from app.services import access_service, scheduling_service, serializers

router = APIRouter(prefix="/appointment-changes", tags=["Appointment changes"])


def _get_change(db: Session, request_id: uuid.UUID) -> AppointmentChangeRequest:
    change = scheduling_repo.change_request(db, request_id)
    if change is None:
        raise NotFoundError("Change request not found.")
    return change


def _assert_view(db: Session, change: AppointmentChangeRequest, viewer: User) -> Appointment:
    appointment = db.get(Appointment, change.appointment_id)
    if appointment is None:
        raise NotFoundError("Appointment not found.")
    if viewer.role == Role.ADMIN:
        return appointment
    if viewer.role == Role.CONSULTANT and appointment.consultant_id == viewer.id:
        return appointment
    if viewer.role == Role.STUDENT and change.requested_by == viewer.id:
        return appointment
    raise ForbiddenError("You do not have access to this change request.")


@router.get("", response_model=ChangeRequestListResponse, summary="List change requests")
def list_change_requests(
    statuses: list[ChangeRequestStatus] | None = Query(default=None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    consultant_id: uuid.UUID | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    status_filter = statuses[0] if statuses and len(statuses) == 1 else None
    if user.role == Role.CONSULTANT:
        items, total = scheduling_repo.list_change_requests(
            db,
            consultant_id=user.id,
            status=status_filter,
            page=page,
            page_size=page_size,
        )
    elif user.role == Role.ADMIN:
        items, total = scheduling_repo.list_change_requests(
            db,
            consultant_id=consultant_id,
            status=status_filter,
            page=page,
            page_size=page_size,
        )
    elif user.role == Role.STUDENT:
        items, total = scheduling_repo.list_change_requests(
            db,
            requester_id=user.id,
            status=status_filter,
            page=page,
            page_size=page_size,
        )
    else:
        raise ForbiddenError("This role cannot view change requests.")
    return {
        "items": [
            serializers.change_request_payload(db, item, include_appointment=True)
            for item in items
        ],
        "total": total,
    }


@router.get("/{request_id}", response_model=ChangeRequestOut, summary="Change request detail")
def get_change_request(
    request_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    change = _get_change(db, request_id)
    _assert_view(db, change, user)
    return serializers.change_request_payload(db, change, include_appointment=True)


@router.post(
    "/{request_id}/approve",
    response_model=AppointmentOut,
    summary="Approve a change request and confirm the replacement slot",
)
def approve_change_request(
    request_id: uuid.UUID,
    payload: ChangeRequestDecision,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    change = _get_change(db, request_id)
    appointment = _assert_view(db, change, user)
    if user.role == Role.CONSULTANT and appointment.consultant_id != user.id:
        raise ForbiddenError("This appointment belongs to another consultant.")
    replacement = scheduling_service.decide_change_request(
        db,
        change=change,
        actor=user,
        approve=True,
        new_starts_at=payload.new_starts_at,
        consultant_note=payload.consultant_note,
    )
    if isinstance(replacement, AppointmentChangeRequest):
        replacement = db.get(Appointment, replacement.new_appointment_id)
    return serializers.appointment_payload(db, replacement, viewer=user)


@router.post(
    "/{request_id}/reject",
    response_model=ChangeRequestOut,
    summary="Reject a change request",
)
def reject_change_request(
    request_id: uuid.UUID,
    payload: ChangeRequestDecision,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    change = _get_change(db, request_id)
    _assert_view(db, change, user)
    resolved = scheduling_service.decide_change_request(
        db,
        change=change,
        actor=user,
        approve=False,
        consultant_note=payload.consultant_note,
    )
    return serializers.change_request_payload(db, resolved, include_appointment=True)


@router.post(
    "/{request_id}/cancel",
    response_model=ChangeRequestOut,
    summary="Withdraw a pending change request (student)",
)
def cancel_change_request(
    request_id: uuid.UUID,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    change = _get_change(db, request_id)
    if change.requested_by != user.id:
        raise ForbiddenError("You can only withdraw your own change requests.")
    resolved = scheduling_service.cancel_change_request(db, change=change, student=user)
    return serializers.change_request_payload(db, resolved, include_appointment=True)
