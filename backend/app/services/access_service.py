"""Centralized ownership and relationship checks.

Frontend role checks are never trusted; every resource access goes through these
helpers before data is returned or mutated.
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, NotFoundError
from app.models import (
    Appointment,
    ParentStudentLink,
    Role,
    StudentProfile,
    User,
)


def get_user_or_404(db: Session, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found.")
    return user


def get_student_or_404(db: Session, student_id: uuid.UUID) -> User:
    student = db.get(User, student_id)
    if student is None or student.role != Role.STUDENT:
        raise NotFoundError("Student not found.")
    return student


def parent_children_ids(db: Session, parent_id: uuid.UUID) -> set[uuid.UUID]:
    rows = db.query(ParentStudentLink.student_id).filter(
        ParentStudentLink.parent_id == parent_id
    ).all()
    return {row[0] for row in rows}


def assert_student_access(db: Session, viewer: User, student_id: uuid.UUID) -> User:
    student = get_student_or_404(db, student_id)
    if viewer.role == Role.ADMIN:
        return student
    if viewer.role == Role.CONSULTANT:
        profile = db.get(StudentProfile, student_id)
        if profile is not None and profile.consultant_id == viewer.id:
            return student
    elif viewer.role == Role.STUDENT:
        if viewer.id == student_id:
            return student
    elif viewer.role == Role.PARENT:
        if student_id in parent_children_ids(db, viewer.id):
            return student
    raise ForbiddenError("You do not have access to this student.")


def assert_consultant_owns_student(db: Session, consultant: User, student_id: uuid.UUID) -> None:
    profile = db.get(StudentProfile, student_id)
    if profile is None or profile.consultant_id != consultant.id:
        raise ForbiddenError("This student is not assigned to you.")


def assert_appointment_access(db: Session, viewer: User, appointment: Appointment) -> None:
    if viewer.role == Role.ADMIN:
        return
    if viewer.role == Role.CONSULTANT and appointment.consultant_id == viewer.id:
        return
    if viewer.role == Role.STUDENT and appointment.student_id == viewer.id:
        return
    if viewer.role == Role.PARENT and appointment.student_id in parent_children_ids(
        db, viewer.id
    ):
        return
    raise ForbiddenError("You do not have access to this appointment.")


def accessible_students(db: Session, viewer: User, *, consultant_id: uuid.UUID | None = None) -> list[User]:
    from app.repositories import users as user_repo

    if viewer.role == Role.CONSULTANT:
        return user_repo.all_students(db, consultant_id=viewer.id)
    if viewer.role == Role.ADMIN:
        return user_repo.all_students(db, consultant_id=consultant_id)
    if viewer.role == Role.STUDENT:
        return [viewer]
    if viewer.role == Role.PARENT:
        children = user_repo.children_of_parent(db, viewer.id)
        return [child for child, _link in children]
    return []
