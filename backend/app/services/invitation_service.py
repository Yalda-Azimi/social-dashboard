"""Invitation lifecycle: creation, redemption and parent–student linking.

Invitation codes are generated with :func:`secrets.choice`, stored as SHA-256
digests, single-use by default, expiring, revocable and attempt-limited.  The
plaintext code is returned only in the creation response.
"""
from __future__ import annotations

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.security import generate_secret_code, hash_secret, hash_password, normalize_secret_code
from app.core.time import ensure_utc, now_utc
from app.models import (
    Invitation,
    InvitationType,
    ParentProfile,
    ParentStudentLink,
    Role,
    StudentProfile,
    User,
    utcnow,
)
from app.repositories import users as user_repo
from app.services import auth_service, notification_service
from app.services.audit_service import record_audit

DEFAULT_EXPIRY_DAYS = 7
MAX_FAILED_ATTEMPTS = 10


def _role_for_type(invitation_type: InvitationType) -> Role:
    if invitation_type == InvitationType.STUDENT_ENROLLMENT:
        return Role.STUDENT
    if invitation_type in (InvitationType.PARENT_ENROLLMENT, InvitationType.PARENT_LINK):
        return Role.PARENT
    return Role.PARENT


def _status(invitation: Invitation) -> str:
    if invitation.revoked_at is not None:
        return "revoked"
    if ensure_utc(invitation.expires_at) <= utcnow():
        return "expired"
    if invitation.used_count >= invitation.max_uses:
        return "used"
    return "active"


def _serialize(db: Session, invitation: Invitation) -> dict:
    student = db.get(User, invitation.student_id) if invitation.student_id else None
    return {
        "id": invitation.id,
        "type": invitation.type,
        "role": invitation.role,
        "full_name": invitation.full_name,
        "email": invitation.email,
        "student_id": invitation.student_id,
        "student_name": student.full_name if student else None,
        "parent_id": invitation.parent_id,
        "consultant_id": invitation.consultant_id,
        "grade_level": invitation.grade_level,
        "school": invitation.school,
        "note": invitation.note,
        "max_uses": invitation.max_uses,
        "used_count": invitation.used_count,
        "failed_attempts": invitation.failed_attempts,
        "expires_at": invitation.expires_at,
        "last_used_at": invitation.last_used_at,
        "revoked_at": invitation.revoked_at,
        "created_at": invitation.created_at,
        "created_by_name": invitation.created_by.full_name if invitation.created_by else None,
        "status": _status(invitation),
    }


def _validate_creator_permissions(
    db: Session,
    actor: User,
    payload,
    *,
    role: Role,
    consultant_id: uuid.UUID | None,
    student: User | None,
    target: User | None,
) -> None:
    if actor.role == Role.ADMIN:
        return
    if actor.role != Role.CONSULTANT:
        raise ForbiddenError("Only staff can create invitations.")
    if payload.type == InvitationType.PASSWORD_RESET:
        raise ForbiddenError("Password reset invitations must be issued by an administrator.")
    if payload.type in (InvitationType.PARENT_LINK, InvitationType.PARENT_ENROLLMENT):
        if student is None:
            raise ValidationError("Select one of your students for this invitation.")
        if student.student_profile is None or student.student_profile.consultant_id != actor.id:
            raise ForbiddenError("You can only invite parents for students assigned to you.")
    if role == Role.STUDENT and consultant_id not in (None, actor.id):
        raise ForbiddenError("You can only enroll students for yourself.")


def create_invitation(
    db: Session,
    *,
    actor: User,
    payload,
    request=None,
) -> tuple[Invitation, str]:
    invitation_type: InvitationType = payload.type
    role = _role_for_type(invitation_type)
    student = None
    target = None
    consultant_id = payload.consultant_id

    if invitation_type == InvitationType.PASSWORD_RESET:
        target = db.get(User, payload.user_id)
        if target is None:
            raise NotFoundError("User not found.")
        role = target.role
        consultant_id = None
    elif payload.student_id:
        student = db.get(User, payload.student_id)
        if student is None or student.role != Role.STUDENT:
            raise ValidationError("Select a valid student account.")

    if role == Role.STUDENT:
        if consultant_id is None:
            if actor.role == Role.CONSULTANT:
                consultant_id = actor.id
            else:
                consultant_id = db.scalar(
                    select(User.id)
                    .where(User.role == Role.CONSULTANT, User.is_active.is_(True))
                    .order_by(User.full_name)
                    .limit(1)
                )
        elif db.get(User, consultant_id) is None:
            raise ValidationError("Select a valid consultant.")

    _validate_creator_permissions(
        db,
        actor,
        payload,
        role=role,
        consultant_id=consultant_id,
        student=student,
        target=target,
    )

    if payload.email and user_repo.get_by_email(db, payload.email) is not None:
        raise ConflictError("An account with this email already exists.", code="email_exists")

    raw_code = generate_secret_code(prefix="EDU", groups=4, group_size=4)
    expires_at = utcnow() + timedelta(days=payload.expires_in_days or DEFAULT_EXPIRY_DAYS)
    invitation = Invitation(
        institute_id=actor.institute_id,
        type=invitation_type,
        code_hash=hash_secret(normalize_secret_code(raw_code)),
        created_by_id=actor.id,
        role=role,
        full_name=payload.full_name,
        email=payload.email,
        student_id=student.id if student else payload.student_id,
        parent_id=payload.parent_id,
        target_user_id=target.id if target else None,
        consultant_id=consultant_id,
        grade_level=payload.grade_level,
        school=payload.school,
        note=payload.note,
        max_uses=payload.max_uses,
        used_count=0,
        failed_attempts=0,
        max_attempts=MAX_FAILED_ATTEMPTS,
        expires_at=expires_at,
    )
    db.add(invitation)
    db.flush()
    record_audit(
        db,
        actor=actor,
        action="invitation.created",
        entity_type="invitation",
        entity_id=invitation.id,
        details={
            "type": invitation.type.value,
            "role": role.value,
            "student_id": str(invitation.student_id) if invitation.student_id else None,
            "expires_at": invitation.expires_at.isoformat(),
        },
        request=request,
    )
    db.commit()
    return invitation, raw_code


def create_password_reset_invitation(
    db: Session,
    *,
    actor: User,
    user: User,
    expires_in_days: int = 1,
    request=None,
) -> tuple[Invitation, str]:
    if actor.role != Role.ADMIN:
        raise ForbiddenError("Only administrators can issue password reset invitations.")
    if user.id == actor.id:
        raise ValidationError("Use the profile screen to change your own password.")
    raw_code = generate_secret_code(prefix="RST", groups=4, group_size=4)
    invitation = Invitation(
        institute_id=user.institute_id,
        type=InvitationType.PASSWORD_RESET,
        code_hash=hash_secret(normalize_secret_code(raw_code)),
        created_by_id=actor.id,
        role=user.role,
        target_user_id=user.id,
        consultant_id=None,
        max_uses=1,
        used_count=0,
        failed_attempts=0,
        max_attempts=MAX_FAILED_ATTEMPTS,
        expires_at=utcnow() + timedelta(days=max(1, min(expires_in_days, 7))),
        note="Administrator-assisted password reset",
    )
    db.add(invitation)
    db.flush()
    record_audit(
        db,
        actor=actor,
        action="invitation.password_reset_created",
        entity_type="invitation",
        entity_id=invitation.id,
        details={"target_user_id": str(user.id)},
        request=request,
    )
    db.commit()
    return invitation, raw_code


def list_invitations(
    db: Session,
    *,
    actor: User,
    include_revoked: bool = False,
    invitation_type: InvitationType | None = None,
) -> list[Invitation]:
    statement = select(Invitation)
    if actor.role != Role.ADMIN:
        if actor.role != Role.CONSULTANT:
            raise ForbiddenError("You cannot view invitations.")
        statement = statement.where(Invitation.created_by_id == actor.id)
    if not include_revoked:
        statement = statement.where(Invitation.revoked_at.is_(None))
    if invitation_type:
        statement = statement.where(Invitation.type == invitation_type)
    return list(db.scalars(statement.order_by(Invitation.created_at.desc())))


def revoke_invitation(db: Session, *, actor: User, invitation_id: uuid.UUID, request=None) -> Invitation:
    invitation = db.get(Invitation, invitation_id)
    if invitation is None:
        raise NotFoundError("Invitation not found.")
    if actor.role != Role.ADMIN and invitation.created_by_id != actor.id:
        raise ForbiddenError("You cannot revoke this invitation.")
    if invitation.revoked_at is None:
        invitation.revoked_at = utcnow()
        record_audit(
            db,
            actor=actor,
            action="invitation.revoked",
            entity_type="invitation",
            entity_id=invitation.id,
            details={"type": invitation.type.value},
            request=request,
        )
        db.commit()
    return invitation


def _lookup(db: Session, raw_code: str) -> Invitation:
    digest = hash_secret(normalize_secret_code(raw_code))
    invitation = db.scalar(select(Invitation).where(Invitation.code_hash == digest))
    generic = ValidationError(
        "This invitation code is invalid, expired or already used.",
        code="invalid_invitation",
    )
    if invitation is None:
        raise generic
    if invitation.failed_attempts >= invitation.max_attempts:
        raise generic
    if invitation.revoked_at is not None:
        raise generic
    if ensure_utc(invitation.expires_at) <= utcnow():
        invitation.failed_attempts += 1
        db.commit()
        raise generic
    if invitation.used_count >= invitation.max_uses:
        raise generic
    return invitation


def _mark_used(db: Session, invitation: Invitation) -> None:
    invitation.used_count += 1
    invitation.last_used_at = utcnow()
    if invitation.used_count >= invitation.max_uses:
        invitation.revoked_at = utcnow()


def _create_enrollment_user(
    db: Session,
    *,
    invitation: Invitation,
    payload,
    role: Role,
) -> User:
    username = auth_service.normalize_username(payload.username)
    if not auth_service.username_available(db, username):
        raise ConflictError("This username is already taken.", code="username_taken")
    email = invitation.email
    if email and user_repo.get_by_email(db, email) is not None:
        raise ConflictError("An account with this email already exists.", code="email_exists")
    full_name = (payload.full_name or invitation.full_name or "").strip()
    if len(full_name) < 2:
        raise ValidationError("A full name is required to activate the account.")

    user = User(
        institute_id=invitation.institute_id,
        username=username,
        email=email,
        password_hash=hash_password(payload.password),
        full_name=full_name,
        phone=payload.phone,
        role=role,
        is_active=True,
        locale=payload.locale,
        password_changed_at=utcnow(),
    )
    db.add(user)
    db.flush()

    if role == Role.STUDENT:
        user.student_profile = StudentProfile(
            user_id=user.id,
            consultant_id=invitation.consultant_id,
            grade_level=invitation.grade_level,
            school=invitation.school,
        )
    else:
        user.parent_profile = ParentProfile(user_id=user.id)
        if invitation.student_id:
            student = db.get(User, invitation.student_id)
            if student is None or student.role != Role.STUDENT:
                raise ValidationError("The student for this invitation no longer exists.")
            if not user_repo.link_exists(db, user.id, student.id):
                db.add(
                    ParentStudentLink(
                        parent_id=user.id,
                        student_id=student.id,
                        relationship_label="Guardian",
                        is_primary=True,
                    )
                )
    notification_service.get_or_create_preferences(db, user.id)
    notification_service.notify(
        db,
        user_id=user.id,
        notification_type=notification_service.NotificationType.ACCOUNT_CREATED,
        title="حساب کاربری شما فعال شد",
        body="خوش آمدید. برای امنیت بیشتر رمز عبور خود را در بخش تنظیمات تغییر دهید.",
        data={"source": "invitation"},
    )
    return user


def activate_enrollment(
    db: Session,
    *,
    payload,
    user_agent: str | None = None,
    ip_address: str | None = None,
    request=None,
) -> dict:
    invitation = _lookup(db, payload.code)
    if invitation.type not in (
        InvitationType.STUDENT_ENROLLMENT,
        InvitationType.PARENT_ENROLLMENT,
    ):
        raise ValidationError(
            "This invitation cannot be used to create an account.", code="wrong_invitation_type"
        )
    role = _role_for_type(invitation.type)
    if auth_service.normalize_username(payload.username) and not auth_service.username_available(
        db, auth_service.normalize_username(payload.username)
    ):
        raise ConflictError("This username is already taken.", code="username_taken")

    user = _create_enrollment_user(db, invitation=invitation, payload=payload, role=role)
    _mark_used(db, invitation)
    codes = auth_service.generate_recovery_codes(db, user=user, actor=user, request=request)
    tokens = auth_service.issue_tokens(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    record_audit(
        db,
        actor=user,
        action="invitation.activated",
        entity_type="invitation",
        entity_id=invitation.id,
        details={"role": role.value, "type": invitation.type.value},
        request=request,
    )
    db.commit()
    return {**tokens, "recovery_codes": codes, "enrollment_type": invitation.type}


def link_parent_with_code(
    db: Session,
    *,
    parent: User,
    payload,
    request=None,
) -> ParentStudentLink:
    invitation = _lookup(db, payload.code)
    if invitation.type not in (InvitationType.PARENT_LINK, InvitationType.PARENT_ENROLLMENT):
        raise ValidationError("This invitation is not a parent–student link.", code="wrong_invitation_type")
    if invitation.parent_id is not None and invitation.parent_id != parent.id:
        raise ForbiddenError("This invitation belongs to another parent.")
    if not invitation.student_id:
        raise ValidationError("This invitation has no student attached.")
    student = db.get(User, invitation.student_id)
    if student is None or student.role != Role.STUDENT:
        raise ValidationError("The student for this invitation no longer exists.")
    if user_repo.link_exists(db, parent.id, student.id):
        raise ConflictError("This student is already linked to your account.", code="link_exists")
    link = ParentStudentLink(
        parent_id=parent.id,
        student_id=student.id,
        relationship_label=payload.relationship_label or "Guardian",
        is_primary=True,
    )
    db.add(link)
    _mark_used(db, invitation)
    record_audit(
        db,
        actor=parent,
        action="parent_student_link.invitation_used",
        entity_type="parent_student_link",
        entity_id=link.id,
        details={"invitation_id": str(invitation.id), "student_id": str(student.id)},
        request=request,
    )
    if student.student_profile and student.student_profile.consultant_id:
        notification_service.notify(
            db,
            user_id=student.student_profile.consultant_id,
            notification_type=notification_service.NotificationType.SYSTEM,
            title="Parent account linked",
            body=f"{parent.full_name} is now linked to {student.full_name}.",
            data={"parent_id": str(parent.id), "student_id": str(student.id)},
        )
    db.commit()
    return link


def reset_password_with_invitation(
    db: Session,
    *,
    payload,
    user_agent: str | None = None,
    ip_address: str | None = None,
    request=None,
) -> dict:
    invitation = _lookup(db, payload.code)
    if invitation.type != InvitationType.PASSWORD_RESET:
        raise ValidationError("This invitation cannot be used to reset a password.", code="wrong_invitation_type")
    if invitation.target_user_id is None:
        raise ValidationError("This invitation has no account attached.", code="invalid_invitation")
    user = db.get(User, invitation.target_user_id)
    if user is None or not user.is_active:
        raise ValidationError("The account is no longer active.", code="account_disabled")
    auth_service.set_password(
        db,
        user=user,
        new_password=payload.new_password,
        actor=user,
        request=request,
        revoke_sessions=True,
    )
    _mark_used(db, invitation)
    codes = auth_service.generate_recovery_codes(db, user=user, actor=user, request=request)
    tokens = auth_service.issue_tokens(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    record_audit(
        db,
        actor=user,
        action="auth.password_reset_via_invitation",
        entity_type="user",
        entity_id=user.id,
        details={"invitation_id": str(invitation.id)},
        request=request,
    )
    db.commit()
    return {**tokens, "recovery_codes": codes, "enrollment_type": InvitationType.PASSWORD_RESET}


def serialize(db: Session, invitation: Invitation) -> dict:
    return _serialize(db, invitation)
