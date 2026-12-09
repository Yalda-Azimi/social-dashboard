"""Current-user profile, role settings and notification preferences."""
from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_consultant, require_student
from app.core.errors import ForbiddenError, ValidationError
from app.models import Role, StudentProfile, User
from app.repositories import users as user_repo
from app.schemas.common import Message
from app.schemas.communication import (
    NotificationPreferenceOut,
    NotificationPreferenceUpdate,
)
from app.schemas.users import (
    ConsultantSelfUpdate,
    ProfileOut,
    ProfileUpdate,
    StudentProfileUpdate,
)
from app.services import notification_service, serializers
from app.services.audit_service import record_audit

router = APIRouter(prefix="/users", tags=["Users"])


def _profile_payload(db: Session, user: User) -> dict:
    consultant_profile = user.consultant_profile
    student_profile = user.student_profile
    student_name = None
    if student_profile and student_profile.consultant_id:
        consultant = db.get(User, student_profile.consultant_id)
        student_name = consultant.full_name if consultant else None
    children = []
    linked_students = []
    if user.role == Role.PARENT:
        children = [
            serializers.child_summary_payload(child, link)
            for child, link in user_repo.children_of_parent(db, user.id)
        ]
    if user.role == Role.CONSULTANT:
        linked_students = [
            {
                "id": student.id,
                "full_name": student.full_name,
                "email": student.email,
                "username": student.username,
                "grade_level": student.student_profile.grade_level
                if student.student_profile
                else None,
                "school": student.student_profile.school if student.student_profile else None,
                "relationship_label": "Student",
                "is_primary": True,
            }
            for student in user_repo.list_students_for_consultant(db, user.id)
        ]
    return {
        "user": user,
        "consultant_profile": consultant_profile,
        "student_profile": {
            "grade_level": student_profile.grade_level,
            "school": student_profile.school,
            "date_of_birth": student_profile.date_of_birth,
            "enrollment_date": student_profile.enrollment_date,
            "consultant_id": student_profile.consultant_id,
            "consultant_name": student_name,
        }
        if student_profile
        else None,
        "parent_profile": user.parent_profile,
        "children": children,
        "linked_students": linked_students,
    }


@router.get("/me", response_model=ProfileOut, summary="Get the current user's profile")
def get_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _profile_payload(db, user)


@router.patch("/me", response_model=ProfileOut, summary="Update contact and locale details")
def update_profile(
    payload: ProfileUpdate,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone.strip() or None
    if payload.locale is not None:
        user.locale = payload.locale
    record_audit(
        db,
        actor=user,
        action="profile.updated",
        entity_type="user",
        entity_id=user.id,
        details=payload.model_dump(exclude_unset=True),
        request=request,
    )
    db.commit()
    db.refresh(user)
    return _profile_payload(db, user)


@router.patch(
    "/me/consultant",
    response_model=ProfileOut,
    summary="Update consultant practice settings and parent visibility",
)
def update_consultant_profile(
    payload: ConsultantSelfUpdate,
    request: Request,
    user: User = Depends(require_consultant),
    db: Session = Depends(get_db),
):
    profile = user.consultant_profile
    if profile is None:
        raise ValidationError("Consultant profile is missing.")
    updates = payload.model_dump(exclude_unset=True)
    if "timezone" in updates and updates["timezone"]:
        try:
            ZoneInfo(updates["timezone"])
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValidationError("Unknown timezone.") from exc
    for key, value in updates.items():
        setattr(profile, key, value)
    record_audit(
        db,
        actor=user,
        action="consultant_settings.updated",
        entity_type="consultant_profile",
        entity_id=user.id,
        details={"keys": list(updates.keys())},
        request=request,
    )
    db.commit()
    db.refresh(user)
    return _profile_payload(db, user)


@router.patch(
    "/me/student",
    response_model=ProfileOut,
    summary="Update the current student's academic profile",
)
def update_student_profile(
    payload: StudentProfileUpdate,
    request: Request,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    profile = user.student_profile
    if profile is None:
        profile = StudentProfile(user_id=user.id)
        db.add(profile)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    record_audit(
        db,
        actor=user,
        action="student_profile.updated",
        entity_type="student_profile",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    db.refresh(user)
    return _profile_payload(db, user)


@router.get(
    "/me/notification-preferences",
    response_model=NotificationPreferenceOut,
    summary="Get notification preferences",
)
def get_preferences(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return notification_service.get_or_create_preferences(db, user.id)


@router.patch(
    "/me/notification-preferences",
    response_model=NotificationPreferenceOut,
    summary="Update notification preferences",
)
def update_preferences(
    payload: NotificationPreferenceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    preference = notification_service.get_or_create_preferences(db, user.id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(preference, key, value)
    db.commit()
    db.refresh(preference)
    return preference
