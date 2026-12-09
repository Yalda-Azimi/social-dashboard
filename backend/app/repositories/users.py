"""Database access for users, profiles and parent–student links."""
from __future__ import annotations

import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import (
    ConsultantProfile,
    ParentProfile,
    ParentStudentLink,
    Role,
    StudentProfile,
    User,
)


def get_by_id(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))


def get_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.username) == username.strip().lower()))


def get_with_profiles(db: Session, user_id: uuid.UUID) -> User | None:
    return db.scalar(
        select(User)
        .options(
            joinedload(User.consultant_profile),
            joinedload(User.student_profile),
            joinedload(User.parent_profile),
        )
        .where(User.id == user_id)
    )


def list_users(
    db: Session,
    *,
    role: Role | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[User], int]:
    statement = select(User)
    count_statement = select(func.count(User.id))
    filters = []
    if role is not None:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active == is_active)
    if search:
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(User.full_name).like(pattern),
                func.lower(User.email).like(pattern),
                func.lower(User.username).like(pattern),
            )
        )
    for condition in filters:
        statement = statement.where(condition)
        count_statement = count_statement.where(condition)
    total = db.scalar(count_statement) or 0
    statement = (
        statement.order_by(User.full_name)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(db.scalars(statement)), total


def list_students_for_consultant(db: Session, consultant_id: uuid.UUID) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .join(StudentProfile, StudentProfile.user_id == User.id)
            .options(joinedload(User.student_profile))
            .where(StudentProfile.consultant_id == consultant_id, User.role == Role.STUDENT)
            .order_by(User.full_name)
        ).unique()
    )


def all_students(db: Session, consultant_id: uuid.UUID | None = None) -> list[User]:
    statement = (
        select(User)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .options(joinedload(User.student_profile))
        .where(User.role == Role.STUDENT)
    )
    if consultant_id:
        statement = statement.where(StudentProfile.consultant_id == consultant_id)
    return list(db.scalars(statement.order_by(User.full_name)).unique())


def get_student_profile(db: Session, student_id: uuid.UUID) -> StudentProfile | None:
    return db.get(StudentProfile, student_id)


def consultant_of_student(db: Session, student_id: uuid.UUID) -> User | None:
    profile = db.get(StudentProfile, student_id)
    if profile is None or profile.consultant_id is None:
        return None
    return db.get(User, profile.consultant_id)


def children_of_parent(db: Session, parent_id: uuid.UUID) -> list[tuple[User, ParentStudentLink]]:
    rows = db.execute(
        select(User, ParentStudentLink)
        .join(ParentStudentLink, ParentStudentLink.student_id == User.id)
        .options(joinedload(User.student_profile))
        .where(ParentStudentLink.parent_id == parent_id)
        .order_by(User.full_name)
    ).unique()
    return [(row[0], row[1]) for row in rows]


def parents_of_student(db: Session, student_id: uuid.UUID) -> list[tuple[User, ParentStudentLink]]:
    rows = db.execute(
        select(User, ParentStudentLink)
        .join(ParentStudentLink, ParentStudentLink.parent_id == User.id)
        .where(ParentStudentLink.student_id == student_id)
        .order_by(User.full_name)
    ).unique()
    return [(row[0], row[1]) for row in rows]


def link_exists(db: Session, parent_id: uuid.UUID, student_id: uuid.UUID) -> bool:
    return db.scalar(
        select(func.count(ParentStudentLink.id)).where(
            ParentStudentLink.parent_id == parent_id,
            ParentStudentLink.student_id == student_id,
        )
    ) > 0


def list_links(db: Session) -> list[ParentStudentLink]:
    return list(
        db.scalars(
            select(ParentStudentLink).order_by(ParentStudentLink.created_at.desc())
        )
    )


def count_by_role(db: Session, role: Role, active: bool | None = None) -> int:
    statement = select(func.count(User.id)).where(User.role == role)
    if active is not None:
        statement = statement.where(User.is_active == active)
    return db.scalar(statement) or 0


def ensure_profile(db: Session, user: User) -> None:
    if user.role == Role.CONSULTANT and user.consultant_profile is None:
        user.consultant_profile = ConsultantProfile(user_id=user.id)
    elif user.role == Role.STUDENT and user.student_profile is None:
        user.student_profile = StudentProfile(user_id=user.id)
    elif user.role == Role.PARENT and user.parent_profile is None:
        user.parent_profile = ParentProfile(user_id=user.id)
