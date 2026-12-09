"""Administrator user management and platform-level statistics."""
from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.security import hash_password
from app.core.time import ensure_utc, now_utc
from app.models import (
    Appointment,
    AuditLog,
    ConsultantProfile,
    ContactRequestStatus,
    Institute,
    ParentContactRequest,
    ParentProfile,
    ParentStudentLink,
    Role,
    StudentProfile,
    StudyReport,
    User,
    utcnow,
)
from app.repositories import users as user_repo
from app.services import auth_service, notification_service
from app.services.audit_service import record_audit


def default_institute(db: Session) -> Institute:
    institute = db.scalar(select(Institute).where(Institute.slug == "default"))
    if institute is None:
        institute = Institute(name="EduBridge Institute", slug="default", timezone="Asia/Tehran")
        db.add(institute)
        db.flush()
    return institute


def create_user(db: Session, *, payload, actor: User, request=None) -> User:
    username = payload.username or (payload.email.split("@")[0] if payload.email else None)
    if not username:
        raise ValidationError("Provide a username for the account.")
    username = auth_service.normalize_username(username)
    if user_repo.get_by_username(db, username):
        raise ConflictError("This username already exists.", code="username_exists")
    if payload.email and user_repo.get_by_email(db, payload.email):
        raise ConflictError("An account with this email already exists.", code="email_exists")
    institute = default_institute(db)
    user = User(
        institute_id=institute.id,
        username=username,
        email=payload.email.strip().lower() if payload.email else None,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        role=payload.role,
        is_active=True,
        locale=payload.locale,
        password_changed_at=utcnow(),
    )
    db.add(user)
    db.flush()

    if payload.role == Role.CONSULTANT:
        user.consultant_profile = ConsultantProfile(
            user_id=user.id,
            title=payload.consultant_title or "Educational Consultant",
            timezone=payload.consultant_timezone or institute.timezone,
        )
    elif payload.role == Role.STUDENT:
        consultant_id = payload.consultant_id
        if consultant_id:
            consultant = db.get(User, consultant_id)
            if consultant is None or consultant.role != Role.CONSULTANT:
                raise ValidationError("The selected consultant is invalid.")
        user.student_profile = StudentProfile(
            user_id=user.id,
            consultant_id=consultant_id,
            grade_level=payload.grade_level,
            school=payload.school,
        )
    elif payload.role == Role.PARENT:
        user.parent_profile = ParentProfile(user_id=user.id, occupation=payload.occupation)
        for student_id in payload.link_student_ids:
            student = db.get(User, student_id)
            if student is None or student.role != Role.STUDENT:
                raise ValidationError("One of the selected students is invalid.")
            db.add(
                ParentStudentLink(
                    parent_id=user.id,
                    student_id=student_id,
                    relationship_label="Guardian",
                    is_primary=True,
                )
            )

    notification_service.get_or_create_preferences(db, user.id)
    notification_service.notify(
        db,
        user_id=user.id,
        notification_type=notification_service.NotificationType.ACCOUNT_CREATED,
        title="Welcome to EduBridge",
        body="Your account is ready. Please change your password after signing in.",
        data={},
    )
    record_audit(
        db,
        actor=actor,
        action="admin.user_created",
        entity_type="user",
        entity_id=user.id,
        details={"role": user.role.value, "email": user.email},
        request=request,
    )
    db.commit()
    return user


def update_user(db: Session, *, user: User, payload, actor: User, request=None) -> User:
    if payload.username is not None:
        username = auth_service.normalize_username(payload.username)
        existing = user_repo.get_by_username(db, username)
        if existing is not None and existing.id != user.id:
            raise ConflictError("This username already exists.", code="username_exists")
        user.username = username
    if payload.reset_password is not None:
        if user.id == actor.id:
            raise ValidationError("Use the profile screen to change your own password.")
        user.password_hash = hash_password(payload.reset_password)
        auth_service.revoke_all_sessions(db, user.id)
    if payload.is_active is not None:
        if user.id == actor.id and payload.is_active is False:
            raise ValidationError("You cannot deactivate your own administrator account.")
        user.is_active = payload.is_active
        if not payload.is_active:
            auth_service.revoke_all_sessions(db, user.id)
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        user.phone = payload.phone
    if payload.locale is not None:
        user.locale = payload.locale
    record_audit(
        db,
        actor=actor,
        action="admin.user_updated",
        entity_type="user",
        entity_id=user.id,
        details={
            "is_active": payload.is_active,
            "password_reset": payload.reset_password is not None,
        },
        request=request,
    )
    db.commit()
    return user


def create_link(db: Session, *, payload, actor: User, request=None) -> ParentStudentLink:
    parent = db.get(User, payload.parent_id)
    student = db.get(User, payload.student_id)
    if parent is None or parent.role != Role.PARENT:
        raise ValidationError("Select a valid parent account.")
    if student is None or student.role != Role.STUDENT:
        raise ValidationError("Select a valid student account.")
    if user_repo.link_exists(db, parent.id, student.id):
        raise ConflictError("This parent is already linked to the student.", code="link_exists")
    link = ParentStudentLink(
        parent_id=parent.id,
        student_id=student.id,
        relationship_label=payload.relationship_label,
        is_primary=payload.is_primary,
    )
    db.add(link)
    record_audit(
        db,
        actor=actor,
        action="admin.parent_student_linked",
        entity_type="parent_student_link",
        entity_id=link.id,
        details={"parent_id": str(parent.id), "student_id": str(student.id)},
        request=request,
    )
    db.commit()
    return link


def update_link(db: Session, *, link: ParentStudentLink, payload, actor: User, request=None) -> ParentStudentLink:
    if payload.relationship_label is not None:
        link.relationship_label = payload.relationship_label
    if payload.is_primary is not None:
        link.is_primary = payload.is_primary
    record_audit(
        db,
        actor=actor,
        action="admin.parent_student_link_updated",
        entity_type="parent_student_link",
        entity_id=link.id,
        request=request,
    )
    db.commit()
    return link


def delete_link(db: Session, *, link: ParentStudentLink, actor: User, request=None) -> None:
    record_audit(
        db,
        actor=actor,
        action="admin.parent_student_unlinked",
        entity_type="parent_student_link",
        entity_id=link.id,
        details={"parent_id": str(link.parent_id), "student_id": str(link.student_id)},
        request=request,
    )
    db.delete(link)
    db.commit()


def get_link(db: Session, link_id: uuid.UUID) -> ParentStudentLink:
    link = db.get(ParentStudentLink, link_id)
    if link is None:
        raise NotFoundError("Parent–student link not found.")
    return link


def list_links(db: Session) -> list[ParentStudentLink]:
    return user_repo.list_links(db)


def _count(db: Session, model, *conditions) -> int:
    statement = select(func.count()).select_from(model)
    for condition in conditions:
        statement = statement.where(condition)
    return db.scalar(statement) or 0


def statistics(db: Session) -> dict:
    from app.core.time import combine_local, local_date, week_bounds
    from app.services import settings_service
    from datetime import time

    tz = settings_service.reporting_timezone(db)
    today = local_date(now_utc(), tz)
    day_start = combine_local(today, time(0, 0), tz)
    day_end = day_start + timedelta(days=1)
    week_start, _week_end = week_bounds(today, settings_service.week_start_day(db))
    week_start_dt = combine_local(week_start, time(0, 0), tz)
    week_end_dt = combine_local(week_start + timedelta(days=7), time(0, 0), tz)
    return {
        "total_users": _count(db, User),
        "total_students": _count(db, User, User.role == Role.STUDENT),
        "total_parents": _count(db, User, User.role == Role.PARENT),
        "total_consultants": _count(db, User, User.role == Role.CONSULTANT),
        "active_accounts": _count(db, User, User.is_active.is_(True)),
        "inactive_accounts": _count(db, User, User.is_active.is_(False)),
        "appointments_today": _count(
            db,
            Appointment,
            Appointment.starts_at >= day_start,
            Appointment.starts_at < day_end,
        ),
        "appointments_this_week": _count(
            db,
            Appointment,
            Appointment.starts_at >= week_start_dt,
            Appointment.starts_at < week_end_dt,
        ),
        "reports_today": _count(db, StudyReport, StudyReport.report_date == today),
        "new_contact_requests": _count(
            db,
            ParentContactRequest,
            ParentContactRequest.status == ContactRequestStatus.NEW,
        ),
    }


def audit_entries(db: Session, limit: int = 20) -> list[AuditLog]:
    return list(db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)))
