"""Parent contact-request endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status as http_status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant_or_admin, require_parent
from app.core.rate_limit import rate_limit
from app.models import ContactRequestStatus, Role, User
from app.repositories import contacts as contact_repo
from app.schemas.communication import (
    ContactRequestCreate,
    ContactRequestListResponse,
    ContactRequestOut,
    ContactRequestUpdate,
)
from app.services import contact_service

router = APIRouter(prefix="/contact-requests", tags=["Parent contact requests"])


@router.post(
    "",
    response_model=ContactRequestOut,
    status_code=http_status.HTTP_201_CREATED,
    summary="Submit a contact request (parent)",
    dependencies=[Depends(rate_limit("contact_request", 10))],
)
def create_contact_request(
    payload: ContactRequestCreate,
    user: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    contact = contact_service.create_request(db, parent=user, payload=payload)
    return contact_service.serialize(contact, user)


@router.get("", response_model=ContactRequestListResponse, summary="List contact requests")
def list_contact_requests(
    status: ContactRequestStatus | None = None,
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == Role.PARENT:
        items, total = contact_repo.list_requests(
            db, parent_id=user.id, status=status, search=search, page=page, page_size=page_size
        )
        counts = contact_repo.counts_by_status(db, parent_id=user.id)
    elif user.role == Role.CONSULTANT:
        items, total = contact_repo.list_requests(
            db,
            consultant_id=user.id,
            status=status,
            search=search,
            page=page,
            page_size=page_size,
        )
        counts = contact_repo.counts_by_status(db, consultant_id=user.id)
    elif user.role == Role.ADMIN:
        items, total = contact_repo.list_requests(
            db, status=status, search=search, page=page, page_size=page_size
        )
        counts = contact_repo.counts_by_status(db)
    else:
        items, total, counts = [], 0, {}
    return {
        "items": [contact_service.serialize(item, user) for item in items],
        "total": total,
        "counts_by_status": counts,
    }


@router.get(
    "/{request_id}",
    response_model=ContactRequestOut,
    summary="Contact request detail",
)
def get_contact_request(
    request_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contact = contact_service.get_request_or_404(db, request_id)
    contact_service.assert_can_view(db, contact, user)
    return contact_service.serialize(contact, user)


@router.patch(
    "/{request_id}",
    response_model=ContactRequestOut,
    summary="Advance a contact request workflow (consultant/admin)",
)
def update_contact_request(
    request_id: uuid.UUID,
    payload: ContactRequestUpdate,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    contact = contact_service.get_request_or_404(db, request_id)
    updated = contact_service.update_status(
        db,
        contact=contact,
        actor=user,
        status=payload.status,
        outcome_notes=payload.outcome_notes,
        internal_notes=payload.internal_notes,
        follow_up_at=payload.follow_up_at,
        priority=payload.priority,
    )
    return contact_service.serialize(updated, user)
