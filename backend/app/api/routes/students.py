"""Student roster and profile management for staff."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_consultant_or_admin
from app.core.errors import ForbiddenError
from app.models import Role, StudentProfile, User
from app.repositories import users as user_repo
from app.schemas.users import StudentProfileUpdate, StudentSummary
from app.services import access_service, serializers
from app.services.audit_service import record_audit

router = APIRouter(prefix="/students", tags=["Students"])


def _summary(db: Session, student: User) -> dict:
    profile = student.student_profile or db.get(StudentProfile, student.id)
    consultant = db.get(User, profile.consultant_id) if profile and profile.consultant_id else None
    parents = [
        {
            "id": parent.id,
            "full_name": parent.full_name,
            "email": parent.email,
            "grade_level": None,
            "school": None,
            "relationship_label": link.relationship_label,
            "is_primary": link.is_primary,
        }
        for parent, link in user_repo.parents_of_student(db, student.id)
    ]
    return {
        "id": student.id,
        "full_name": student.full_name,
        "email": student.email,
        "username": student.username,
        "phone": student.phone,
        "grade_level": profile.grade_level if profile else None,
        "school": profile.school if profile else None,
        "date_of_birth": profile.date_of_birth if profile else None,
        "enrollment_date": profile.enrollment_date if profile else None,
        "notes_private": profile.notes_private if profile else None,
        "is_active": student.is_active,
        "consultant_id": profile.consultant_id if profile else None,
        "consultant_name": consultant.full_name if consultant else None,
        "parents": parents,
    }


@router.get("", response_model=list[StudentSummary], summary="List students")
def list_students(
    consultant_id: uuid.UUID | None = None,
    search: str | None = Query(default=None, max_length=100),
    active_only: bool = False,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    if user.role == Role.CONSULTANT:
        students = user_repo.list_students_for_consultant(db, user.id)
    else:
        students = user_repo.all_students(db, consultant_id=consultant_id)
    if active_only:
        students = [student for student in students if student.is_active]
    if search:
        needle = search.strip().lower()
        students = [
            student
            for student in students
            if needle in student.full_name.lower()
            or needle in (student.email or "").lower()
            or needle in student.username.lower()
        ]
    return [_summary(db, student) for student in students]


@router.get("/{student_id}", response_model=StudentSummary, summary="Student detail")
def get_student(
    student_id: uuid.UUID,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    student = access_service.assert_student_access(db, user, student_id)
    return _summary(db, student)


@router.patch("/{student_id}", response_model=StudentSummary, summary="Update a student profile")
def update_student(
    student_id: uuid.UUID,
    payload: StudentProfileUpdate,
    user: User = Depends(require_consultant_or_admin),
    db: Session = Depends(get_db),
):
    student = access_service.assert_student_access(db, user, student_id)
    if user.role == Role.CONSULTANT:
        access_service.assert_consultant_owns_student(db, user, student_id)
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        profile = StudentProfile(user_id=student_id)
        db.add(profile)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    record_audit(
        db,
        actor=user,
        action="student.updated",
        entity_type="student",
        entity_id=student_id,
        details={"keys": list(payload.model_dump(exclude_unset=True).keys())},
    )
    db.commit()
    db.refresh(student)
    return _summary(db, student)
