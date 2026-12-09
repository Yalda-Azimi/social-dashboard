"""Staff invitation management endpoints."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status as http_status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_consultant_or_admin, require_parent
from app.models import InvitationType, User
from app.schemas.common import Message
from app.schemas.invitations import (
    InvitationCreate,
    InvitationCreated,
    InvitationList,
    InvitationOut,
    ParentLinkRequest,
    ParentLinkResult,
)
from app.services import invitation_service

router = APIRouter(prefix="/invitations", tags=["Invitations"])


@router.post(
    "",
    response_model=InvitationCreated,
    status_code=http_status.HTTP_201_CREATED,
    summary="Create a single-use enrollment, parent-link or reset invitation",
)
def create_invitation(
    payload: InvitationCreate,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    invitation, raw_code = invitation_service.create_invitation(
        db, actor=user, payload=payload
    )
    data = invitation_service.serialize(db, invitation)
    data["code"] = raw_code
    return data


@router.get("", response_model=InvitationList, summary="List invitations you can see")
def list_invitations(
    include_revoked: bool = False,
    invitation_type: InvitationType | None = Query(default=None, alias="type"),
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    items = invitation_service.list_invitations(
        db, actor=user, include_revoked=include_revoked, invitation_type=invitation_type
    )
    data = [invitation_service.serialize(db, item) for item in items]
    return {"items": data, "total": len(data)}


@router.post(
    "/{invitation_id}/revoke",
    response_model=InvitationOut,
    summary="Revoke an invitation immediately",
)
def revoke_invitation(
    invitation_id: uuid.UUID,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    invitation = invitation_service.revoke_invitation(
        db, actor=user, invitation_id=invitation_id
    )
    return invitation_service.serialize(db, invitation)


parent_router = APIRouter(prefix="/parents", tags=["Parents"])


@parent_router.post(
    "/link",
    response_model=ParentLinkResult,
    summary="Link an existing parent account with a verified invitation code",
)
def link_parent(
    payload: ParentLinkRequest,
    user: User = Depends(require_parent),
    db: Session = Depends(get_db),
):
    link = invitation_service.link_parent_with_code(db, parent=user, payload=payload)
    student = db.get(User, link.student_id)
    return {
        "message": "The student was linked to your account.",
        "student_id": link.student_id,
        "student_name": student.full_name if student else "",
        "relationship_label": link.relationship_label,
    }
