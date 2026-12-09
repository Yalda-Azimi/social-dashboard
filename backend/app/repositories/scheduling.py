"""Database access for availability, blocked periods and appointments."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    ACTIVE_APPOINTMENT_STATUSES,
    Appointment,
    AppointmentChangeRequest,
    AppointmentStatus,
    AvailabilityWindow,
    BlockedPeriod,
    ChangeRequestStatus,
    User,
)


def availability_windows(
    db: Session, consultant_id: uuid.UUID, *, active_only: bool = True
) -> list[AvailabilityWindow]:
    statement = select(AvailabilityWindow).where(AvailabilityWindow.consultant_id == consultant_id)
    if active_only:
        statement = statement.where(AvailabilityWindow.is_active.is_(True))
    return list(
        db.scalars(
            statement.order_by(
                AvailabilityWindow.weekday, AvailabilityWindow.start_time
            )
        )
    )


def availability_window(db: Session, window_id: uuid.UUID) -> AvailabilityWindow | None:
    return db.get(AvailabilityWindow, window_id)


def blocked_periods(
    db: Session, consultant_id: uuid.UUID, start: datetime, end: datetime
) -> list[BlockedPeriod]:
    return list(
        db.scalars(
            select(BlockedPeriod).where(
                BlockedPeriod.consultant_id == consultant_id,
                BlockedPeriod.starts_at < end,
                BlockedPeriod.ends_at > start,
            )
        )
    )


def all_blocked_periods(db: Session, consultant_id: uuid.UUID) -> list[BlockedPeriod]:
    return list(
        db.scalars(
            select(BlockedPeriod)
            .where(BlockedPeriod.consultant_id == consultant_id)
            .order_by(BlockedPeriod.starts_at)
        )
    )


def appointments_in_range(
    db: Session,
    consultant_id: uuid.UUID,
    start: datetime,
    end: datetime,
    *,
    include_cancelled: bool = False,
) -> list[Appointment]:
    statement = select(Appointment).where(
        Appointment.consultant_id == consultant_id,
        Appointment.starts_at < end,
        Appointment.ends_at > start,
    )
    if not include_cancelled:
        statement = statement.where(Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES))
    return list(db.scalars(statement.order_by(Appointment.starts_at)))


def student_appointments(
    db: Session,
    student_id: uuid.UUID,
    start: datetime | None = None,
    end: datetime | None = None,
) -> list[Appointment]:
    statement = select(Appointment).where(Appointment.student_id == student_id)
    if start is not None:
        statement = statement.where(Appointment.ends_at >= start)
    if end is not None:
        statement = statement.where(Appointment.starts_at <= end)
    return list(db.scalars(statement.order_by(Appointment.starts_at)))


def appointment(db: Session, appointment_id: uuid.UUID) -> Appointment | None:
    return db.scalar(
        select(Appointment)
        .options(
            joinedload(Appointment.consultant),
            joinedload(Appointment.student),
            joinedload(Appointment.events),
            joinedload(Appointment.change_requests),
        )
        .where(Appointment.id == appointment_id)
    )


def appointment_plain(db: Session, appointment_id: uuid.UUID) -> Appointment | None:
    return db.get(Appointment, appointment_id)


def list_appointments(
    db: Session,
    *,
    consultant_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    statuses: list[AppointmentStatus] | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[Appointment], int]:
    filters = []
    if consultant_id:
        filters.append(Appointment.consultant_id == consultant_id)
    if student_id:
        filters.append(Appointment.student_id == student_id)
    if statuses:
        filters.append(Appointment.status.in_(statuses))
    if start:
        filters.append(Appointment.ends_at >= start)
    if end:
        filters.append(Appointment.starts_at <= end)

    statement = (
        select(Appointment)
        .options(joinedload(Appointment.consultant), joinedload(Appointment.student))
        .where(*filters)
        .order_by(Appointment.starts_at.desc())
    )
    count_statement = select(func.count(Appointment.id)).where(*filters)
    total = db.scalar(count_statement) or 0
    items = list(
        db.scalars(statement.offset((page - 1) * page_size).limit(page_size)).unique()
    )
    return items, total


def overlapping_appointments(
    db: Session,
    consultant_id: uuid.UUID,
    start: datetime,
    end: datetime,
    *,
    exclude_id: uuid.UUID | None = None,
) -> list[Appointment]:
    statement = select(Appointment).where(
        Appointment.consultant_id == consultant_id,
        Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
        Appointment.starts_at < end,
        Appointment.ends_at > start,
    )
    if exclude_id:
        statement = statement.where(Appointment.id != exclude_id)
    return list(db.scalars(statement))


def upcoming_for_consultant(
    db: Session, consultant_id: uuid.UUID, start: datetime, limit: int = 10
) -> list[Appointment]:
    return list(
        db.scalars(
            select(Appointment)
            .options(joinedload(Appointment.consultant), joinedload(Appointment.student))
            .where(
                Appointment.consultant_id == consultant_id,
                Appointment.starts_at >= start,
                Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
            )
            .order_by(Appointment.starts_at)
            .limit(limit)
        ).unique()
    )


def upcoming_for_student(
    db: Session, student_id: uuid.UUID, start: datetime, limit: int = 10
) -> list[Appointment]:
    return list(
        db.scalars(
            select(Appointment)
            .options(joinedload(Appointment.consultant), joinedload(Appointment.student))
            .where(
                Appointment.student_id == student_id,
                Appointment.starts_at >= start,
                Appointment.status.in_(ACTIVE_APPOINTMENT_STATUSES),
            )
            .order_by(Appointment.starts_at)
            .limit(limit)
        ).unique()
    )


def change_request(db: Session, request_id: uuid.UUID) -> AppointmentChangeRequest | None:
    return db.get(AppointmentChangeRequest, request_id)


def pending_change_request_for(
    db: Session, appointment_id: uuid.UUID
) -> AppointmentChangeRequest | None:
    return db.scalar(
        select(AppointmentChangeRequest).where(
            AppointmentChangeRequest.appointment_id == appointment_id,
            AppointmentChangeRequest.status == ChangeRequestStatus.PENDING,
        )
    )


def pending_change_requests(
    db: Session, consultant_id: uuid.UUID
) -> list[AppointmentChangeRequest]:
    return list(
        db.scalars(
            select(AppointmentChangeRequest)
            .join(Appointment, Appointment.id == AppointmentChangeRequest.appointment_id)
            .options(
                joinedload(AppointmentChangeRequest.appointment).joinedload(Appointment.student),
                joinedload(AppointmentChangeRequest.requester),
            )
            .where(
                Appointment.consultant_id == consultant_id,
                AppointmentChangeRequest.status == ChangeRequestStatus.PENDING,
            )
            .order_by(AppointmentChangeRequest.created_at)
        ).unique()
    )


def list_change_requests(
    db: Session,
    *,
    consultant_id: uuid.UUID | None = None,
    requester_id: uuid.UUID | None = None,
    status: ChangeRequestStatus | None = None,
    page: int = 1,
    page_size: int = 50,
) -> tuple[list[AppointmentChangeRequest], int]:
    statement = select(AppointmentChangeRequest).join(
        Appointment, Appointment.id == AppointmentChangeRequest.appointment_id
    )
    count_statement = select(func.count(AppointmentChangeRequest.id)).join(
        Appointment, Appointment.id == AppointmentChangeRequest.appointment_id
    )
    filters = []
    if consultant_id:
        filters.append(Appointment.consultant_id == consultant_id)
    if requester_id:
        filters.append(AppointmentChangeRequest.requested_by == requester_id)
    if status:
        filters.append(AppointmentChangeRequest.status == status)
    if filters:
        statement = statement.where(*filters)
        count_statement = count_statement.where(*filters)
    total = db.scalar(count_statement) or 0
    items = list(
        db.scalars(
            statement.options(
                joinedload(AppointmentChangeRequest.appointment).joinedload(Appointment.student),
                joinedload(AppointmentChangeRequest.requester),
            )
            .order_by(AppointmentChangeRequest.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    return items, total


def lock_consultant(db: Session, consultant_id: uuid.UUID) -> None:
    """Serialize booking operations for one consultant.

    PostgreSQL uses a transaction-scoped advisory lock; SQLite (tests) relies on
    its single-writer behaviour.  The unique partial index remains the final
    guard in both cases.
    """
    bind = db.get_bind()
    if bind.dialect.name == "postgresql":
        db.execute(
            select(func.pg_advisory_xact_lock(func.hashtext(str(consultant_id))))
        )
    else:
        db.execute(select(User.id).where(User.id == consultant_id).with_for_update())
