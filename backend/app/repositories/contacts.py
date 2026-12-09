"""Database access for parent contact requests."""
from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import ContactRequestStatus, ParentContactRequest


def create(db: Session, entity: ParentContactRequest) -> ParentContactRequest:
    db.add(entity)
    db.flush()
    return entity


def get(db: Session, request_id: uuid.UUID) -> ParentContactRequest | None:
    return db.scalar(
        select(ParentContactRequest)
        .options(
            joinedload(ParentContactRequest.parent),
            joinedload(ParentContactRequest.student),
            joinedload(ParentContactRequest.consultant),
        )
        .where(ParentContactRequest.id == request_id)
    )


def list_requests(
    db: Session,
    *,
    consultant_id: uuid.UUID | None = None,
    parent_id: uuid.UUID | None = None,
    status: ContactRequestStatus | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ParentContactRequest], int]:
    filters = []
    if consultant_id:
        filters.append(ParentContactRequest.consultant_id == consultant_id)
    if parent_id:
        filters.append(ParentContactRequest.parent_id == parent_id)
    if status:
        filters.append(ParentContactRequest.status == status)
    if search:
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(ParentContactRequest.description).like(pattern),
                func.lower(ParentContactRequest.contact_phone).like(pattern),
            )
        )

    total = db.scalar(select(func.count(ParentContactRequest.id)).where(*filters)) or 0
    items = list(
        db.scalars(
            select(ParentContactRequest)
            .options(
                joinedload(ParentContactRequest.parent),
                joinedload(ParentContactRequest.student),
                joinedload(ParentContactRequest.consultant),
            )
            .where(*filters)
            .order_by(ParentContactRequest.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).unique()
    )
    return items, total


def counts_by_status(
    db: Session, *, consultant_id: uuid.UUID | None = None, parent_id: uuid.UUID | None = None
) -> dict[str, int]:
    filters = []
    if consultant_id:
        filters.append(ParentContactRequest.consultant_id == consultant_id)
    if parent_id:
        filters.append(ParentContactRequest.parent_id == parent_id)
    rows = db.execute(
        select(ParentContactRequest.status, func.count(ParentContactRequest.id))
        .where(*filters)
        .group_by(ParentContactRequest.status)
    ).all()
    counts = {status.value: 0 for status in ContactRequestStatus}
    for status_value, count in rows:
        key = status_value.value if hasattr(status_value, "value") else str(status_value)
        counts[key] = count
    return counts


def recent_for_consultant(
    db: Session, consultant_id: uuid.UUID, limit: int = 5
) -> list[ParentContactRequest]:
    return list(
        db.scalars(
            select(ParentContactRequest)
            .options(
                joinedload(ParentContactRequest.parent),
                joinedload(ParentContactRequest.student),
                joinedload(ParentContactRequest.consultant),
            )
            .where(ParentContactRequest.consultant_id == consultant_id)
            .order_by(ParentContactRequest.created_at.desc())
            .limit(limit)
        ).unique()
    )
