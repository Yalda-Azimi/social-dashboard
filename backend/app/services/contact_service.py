"""Parent contact request workflow."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models import (
    ContactRequestStatus,
    ParentContactRequest,
    ParentStudentLink,
    Role,
    StudentProfile,
    User,
    utcnow,
)
from app.repositories import contacts as contact_repo
from app.services import notification_service, serializers
from app.services.audit_service import record_audit

_STATUS_RANK = {
    ContactRequestStatus.NEW: 0,
    ContactRequestStatus.ACKNOWLEDGED: 1,
    ContactRequestStatus.IN_PROGRESS: 2,
    ContactRequestStatus.CONTACT_COMPLETED: 3,
}


def create_request(
    db: Session,
    *,
    parent: User,
    payload,
    request=None,
) -> ParentContactRequest:
    if parent.role != Role.PARENT:
        raise ForbiddenError("Only parents can submit contact requests.")
    links = db.query(ParentStudentLink).filter(ParentStudentLink.parent_id == parent.id).all()
    if not links:
        raise ValidationError("Link a student to your account before contacting the consultant.")
    student_id = payload.student_id or links[0].student_id
    if not any(link.student_id == student_id for link in links):
        raise ForbiddenError("You can only contact the consultant about your own child.")
    profile = db.get(StudentProfile, student_id)
    if profile is None or profile.consultant_id is None:
        raise ValidationError("This student has no assigned consultant.")
    consultant = db.get(User, profile.consultant_id)
    if consultant is None or not consultant.is_active:
        raise ValidationError("The consultant is currently unavailable.")

    contact = ParentContactRequest(
        parent_id=parent.id,
        student_id=student_id,
        consultant_id=consultant.id,
        category=payload.category,
        description=payload.description.strip(),
        contact_phone=payload.contact_phone.strip(),
        preferred_contact_at=payload.preferred_contact_at,
        preferred_time_note=payload.preferred_time_note,
        priority=(getattr(payload, "priority", None) or "normal"),
        status=ContactRequestStatus.NEW,
    )
    db.add(contact)
    db.flush()
    notification_service.notify(
        db,
        user_id=consultant.id,
        notification_type=notification_service.NotificationType.PARENT_CONTACT_REQUEST,
        title="New parent contact request",
        body=f"{parent.full_name} requested a call about {payload.category.value.replace('_', ' ')}.",
        data={"contact_request_id": str(contact.id)},
    )
    notification_service.notify(
        db,
        user_id=parent.id,
        notification_type=notification_service.NotificationType.CONTACT_REQUEST_UPDATE,
        title="Contact request received",
        body="Your consultant has been notified. You can track the status here.",
        data={"contact_request_id": str(contact.id)},
    )
    record_audit(
        db,
        actor=parent,
        action="contact_request.created",
        entity_type="parent_contact_request",
        entity_id=contact.id,
        details={"category": contact.category.value, "student_id": str(student_id)},
        request=request,
    )
    db.commit()
    return contact_repo.get(db, contact.id) or contact


def update_status(
    db: Session,
    *,
    contact: ParentContactRequest,
    actor: User,
    status: ContactRequestStatus,
    outcome_notes: str | None = None,
    internal_notes: str | None = None,
    follow_up_at=None,
    priority: str | None = None,
    request=None,
) -> ParentContactRequest:
    if actor.role == Role.CONSULTANT and contact.consultant_id != actor.id:
        raise ForbiddenError("This request belongs to another consultant.")
    if actor.role not in (Role.CONSULTANT, Role.ADMIN):
        raise ForbiddenError("Only consultants can update contact requests.")
    if contact.status in (ContactRequestStatus.CONTACT_COMPLETED, ContactRequestStatus.CANCELLED):
        raise ConflictError("This contact request is already closed.")
    if status == ContactRequestStatus.NEW:
        raise ValidationError("A request cannot be moved back to New.")
    if status == ContactRequestStatus.CANCELLED:
        if contact.status == ContactRequestStatus.CONTACT_COMPLETED:
            raise ConflictError("A completed request cannot be cancelled.")
    else:
        current_rank = _STATUS_RANK.get(contact.status)
        target_rank = _STATUS_RANK.get(status)
        if current_rank is None or target_rank is None:
            raise ValidationError("Unsupported status transition.")
        if target_rank < current_rank:
            raise ConflictError("The request cannot move backwards in its workflow.")
        if status == ContactRequestStatus.CONTACT_COMPLETED and not (outcome_notes or contact.outcome_notes):
            raise ValidationError("Record the call outcome before completing the request.")

    now = utcnow()
    contact.status = status
    if outcome_notes is not None:
        contact.outcome_notes = outcome_notes.strip() or None
    if internal_notes is not None:
        contact.internal_notes = internal_notes.strip() or None
    if follow_up_at is not None:
        contact.follow_up_at = follow_up_at
    if priority in ("normal", "high"):
        contact.priority = priority
    if status == ContactRequestStatus.ACKNOWLEDGED:
        contact.acknowledged_at = contact.acknowledged_at or now
    elif status == ContactRequestStatus.IN_PROGRESS:
        contact.acknowledged_at = contact.acknowledged_at or now
    elif status == ContactRequestStatus.CONTACT_COMPLETED:
        contact.acknowledged_at = contact.acknowledged_at or now
        contact.contact_completed_at = now
    elif status == ContactRequestStatus.CANCELLED:
        contact.cancelled_at = now

    notification_service.notify(
        db,
        user_id=contact.parent_id,
        notification_type=notification_service.NotificationType.CONTACT_REQUEST_UPDATE,
        title="Contact request updated",
        body=f"Your contact request is now {status.value.replace('_', ' ')}.",
        data={"contact_request_id": str(contact.id), "status": status.value},
    )
    record_audit(
        db,
        actor=actor,
        action=f"contact_request.{status.value}",
        entity_type="parent_contact_request",
        entity_id=contact.id,
        details={"outcome": contact.outcome_notes},
        request=request,
    )
    db.commit()
    return contact_repo.get(db, contact.id) or contact


def get_request_or_404(db: Session, request_id: uuid.UUID) -> ParentContactRequest:
    contact = contact_repo.get(db, request_id)
    if contact is None:
        raise NotFoundError("Contact request not found.")
    return contact


def assert_can_view(db: Session, contact: ParentContactRequest, user: User) -> None:
    if user.role == Role.ADMIN:
        return
    if user.role == Role.CONSULTANT and contact.consultant_id == user.id:
        return
    if user.role == Role.PARENT and contact.parent_id == user.id:
        return
    raise ForbiddenError("You cannot access this contact request.")


def serialize(contact: ParentContactRequest, viewer: User | None = None) -> dict:
    include_internal = viewer is None or viewer.role in (Role.CONSULTANT, Role.ADMIN)
    return serializers.contact_request_payload(contact, include_internal=include_internal)
