"""Administrator user management, parent links and audit views."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status as http_status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.errors import NotFoundError
from app.models import Role, User
from app.repositories import users as user_repo
from app.schemas.common import Message
from app.schemas.dashboards import AuditEntryOut
from app.schemas.invitations import InvitationCreated
from app.schemas.users import (
    AdminStats,
    AdminUserCreate,
    AdminUserList,
    AdminUserOut,
    AdminUserUpdate,
    LinkCandidates,
    ParentLinkCreate,
    ParentLinkOut,
    ParentLinkUpdate,
)
from app.services import admin_service, invitation_service, serializers

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/users", response_model=AdminUserList, summary="List user accounts")
def list_users(
    role: Role | None = None,
    is_active: bool | None = None,
    search: str | None = Query(default=None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    items, total = user_repo.list_users(
        db, role=role, is_active=is_active, search=search, page=page, page_size=page_size
    )
    return {
        "items": [serializers.admin_user_payload(db, item) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post(
    "/users",
    response_model=AdminUserOut,
    status_code=http_status.HTTP_201_CREATED,
    summary="Create a user account",
)
def create_user(
    payload: AdminUserCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = admin_service.create_user(db, payload=payload, actor=admin)
    return serializers.admin_user_payload(db, user)


@router.patch(
    "/users/{user_id}",
    response_model=AdminUserOut,
    summary="Update an account, reset a password or deactivate it",
)
def update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = user_repo.get_by_id(db, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    updated = admin_service.update_user(
        db, user=user, payload=payload, actor=admin
    )
    return serializers.admin_user_payload(db, updated)


@router.post(
    "/users/{user_id}/reset-invitation",
    response_model=InvitationCreated,
    status_code=http_status.HTTP_201_CREATED,
    summary="Issue a time-limited password reset invitation",
)
def create_reset_invitation(
    user_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = user_repo.get_by_id(db, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    invitation, raw_code = invitation_service.create_password_reset_invitation(
        db, actor=admin, user=user
    )
    data = invitation_service.serialize(db, invitation)
    data["code"] = raw_code
    return data


@router.get("/stats", response_model=AdminStats, summary="Platform-wide counters")
def stats(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_service.statistics(db)


@router.get("/audit", response_model=list[AuditEntryOut], summary="Recent audit entries")
def audit_entries(
    limit: int = Query(50, ge=1, le=200),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return [
        {
            "id": entry.id,
            "actor_id": entry.actor_id,
            "actor_name": entry.actor.full_name if entry.actor else None,
            "action": entry.action,
            "entity_type": entry.entity_type,
            "entity_id": entry.entity_id,
            "details": entry.details,
            "created_at": entry.created_at,
        }
        for entry in admin_service.audit_entries(db, limit=limit)
    ]


@router.get("/parent-links", response_model=list[ParentLinkOut], summary="List parent–student links")
def list_links(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [serializers.parent_link_payload(link) for link in admin_service.list_links(db)]


@router.post(
    "/parent-links",
    response_model=ParentLinkOut,
    status_code=http_status.HTTP_201_CREATED,
    summary="Link a parent to a student",
)
def create_link(
    payload: ParentLinkCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    link = admin_service.create_link(db, payload=payload, actor=admin)
    refreshed = admin_service.get_link(db, link.id)
    return serializers.parent_link_payload(refreshed)


@router.patch(
    "/parent-links/{link_id}",
    response_model=ParentLinkOut,
    summary="Update a parent–student relationship",
)
def update_link(
    link_id: uuid.UUID,
    payload: ParentLinkUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    link = admin_service.get_link(db, link_id)
    updated = admin_service.update_link(db, link=link, payload=payload, actor=admin)
    refreshed = admin_service.get_link(db, updated.id)
    return serializers.parent_link_payload(refreshed)


@router.delete(
    "/parent-links/{link_id}",
    response_model=Message,
    summary="Remove a parent–student link",
)
def delete_link(
    link_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    link = admin_service.get_link(db, link_id)
    admin_service.delete_link(db, link=link, actor=admin)
    return {"message": "Parent–student link removed."}


@router.get("/link-candidates", response_model=LinkCandidates, summary="Parents and students available for linking")
def link_candidates(_admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    parents = [
        {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "grade_level": None,
            "school": None,
            "relationship_label": "Parent",
            "is_primary": False,
        }
        for user in user_repo.list_users(db, role=Role.PARENT, page_size=500)[0]
    ]
    students = [
        {
            "id": student.id,
            "full_name": student.full_name,
            "email": student.email,
            "grade_level": student.student_profile.grade_level
            if student.student_profile
            else None,
            "school": student.student_profile.school if student.student_profile else None,
            "relationship_label": student.student_profile.grade_level
            if student.student_profile
            else None,
            "is_primary": True,
        }
        for student in user_repo.all_students(db)
        if student.is_active
    ]
    return {"parents": parents, "students": students}
