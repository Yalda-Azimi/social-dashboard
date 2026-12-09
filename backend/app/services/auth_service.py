"""Authentication, invitation activation, recovery and session management."""
from __future__ import annotations

import re
import uuid
from datetime import timedelta

import jwt
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AuthenticationError, ConflictError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_secret_code,
    hash_password,
    hash_secret,
    hash_token,
    normalize_secret_code,
    refresh_token_expires_at,
    verify_password,
)
from app.core.time import ensure_utc, now_utc
from app.models import RecoveryCode, RefreshToken, Role, User, utcnow
from app.repositories import users as user_repo
from app.services.audit_service import record_audit

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{2,39}$")
RECOVERY_CODE_TTL_DAYS = 365
RECOVERY_CODE_COUNT = 8


def normalize_username(raw: str) -> str:
    value = (raw or "").strip().lower()
    if not USERNAME_RE.match(value):
        raise ValidationError(
            "Username must be 3–40 characters using letters, numbers, dots, dashes or underscores.",
            code="invalid_username",
        )
    return value


def username_available(db: Session, username: str) -> bool:
    return user_repo.get_by_username(db, username) is None


def _issue_tokens(
    db: Session,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> dict:
    session_id = uuid.uuid4()
    access = create_access_token(user.id, user.role.value, session_id=session_id)
    refresh = create_refresh_token(user.id, user.role.value, session_id=session_id)
    token_row = RefreshToken(
        id=session_id,
        user_id=user.id,
        token_hash=hash_token(refresh),
        expires_at=refresh_token_expires_at(),
        user_agent=(user_agent or "")[:255] or None,
        ip_address=(ip_address or "")[:64] or None,
    )
    db.add(token_row)
    db.flush()
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_minutes * 60,
        "user": user,
        "_token_id": token_row.id,
    }


def issue_tokens(db: Session, user: User, **kwargs) -> dict:
    """Public wrapper used by invitation activation and password recovery."""
    return _issue_tokens(db, user, **kwargs)


def _find_login_user(db: Session, *, username: str | None, email: str | None) -> User | None:
    if username:
        user = user_repo.get_by_username(db, normalize_username(username))
        if user is not None:
            return user
    if email:
        return user_repo.get_by_email(db, email)
    return None


def login(
    db: Session,
    *,
    username: str | None = None,
    email: str | None = None,
    password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
    request=None,
) -> dict:
    user = _find_login_user(db, username=username, email=email)
    if user is None or not verify_password(password, user.password_hash):
        # Identical response prevents account enumeration.
        raise AuthenticationError("Incorrect username or password.", code="invalid_credentials")
    if not user.is_active:
        raise AuthenticationError("This account has been deactivated.", code="account_disabled")
    user.last_login_at = now_utc()
    tokens = _issue_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    record_audit(
        db,
        actor=user,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return tokens


def refresh_session(
    db: Session,
    *,
    refresh_token: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> dict:
    try:
        payload = decode_token(refresh_token)
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Your session has expired. Please sign in again.", code="refresh_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid refresh token.", code="invalid_refresh_token") from exc
    if payload.get("type") != "refresh":
        raise AuthenticationError("Invalid token type.", code="invalid_token_type")

    token_hash = hash_token(refresh_token)
    stored = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if stored is None:
        raise AuthenticationError("Invalid refresh token.", code="invalid_refresh_token")

    if stored.revoked_at is not None:
        # Token reuse: revoke every session for this account.
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == stored.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        record_audit(
            db,
            actor=None,
            action="auth.refresh_reuse_detected",
            entity_type="refresh_token",
            entity_id=stored.id,
            details={"user_id": str(stored.user_id)},
        )
        db.commit()
        raise AuthenticationError(
            "This session is no longer valid. Please sign in again.", code="refresh_reused"
        )

    if ensure_utc(stored.expires_at) < utcnow():
        raise AuthenticationError("Your session has expired. Please sign in again.", code="refresh_expired")

    user = db.get(User, stored.user_id)
    if user is None:
        raise AuthenticationError("Account no longer exists.", code="account_missing")
    if not user.is_active:
        raise AuthenticationError("This account has been deactivated.", code="account_disabled")

    tokens = _issue_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    stored.revoked_at = utcnow()
    stored.replaced_by_id = tokens["_token_id"]
    db.commit()
    return tokens


def refresh_token_owner(db: Session, refresh_token: str | None) -> User | None:
    """Return the active owner of a refresh token, if it is still valid."""
    if not refresh_token:
        return None
    stored = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
    )
    if stored is None or stored.revoked_at is not None:
        return None
    return db.get(User, stored.user_id)


def logout(db: Session, *, refresh_token: str | None, actor: User | None = None) -> None:
    if refresh_token:
        stored = db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_token))
        )
        if stored is not None and stored.revoked_at is None:
            stored.revoked_at = utcnow()
            if actor:
                record_audit(
                    db, actor=actor, action="auth.logout", entity_type="user", entity_id=actor.id
                )
            db.commit()


def revoke_all_sessions(
    db: Session, user_id: uuid.UUID, *, except_session_id: uuid.UUID | None = None
) -> None:
    statement = update(RefreshToken).where(
        RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
    )
    if except_session_id is not None:
        statement = statement.where(RefreshToken.id != except_session_id)
    db.execute(statement.values(revoked_at=utcnow()))


def logout_all(
    db: Session, *, user: User, keep_current: bool = False, current_session_id: uuid.UUID | None = None
) -> int:
    if keep_current and current_session_id:
        revoke_all_sessions(db, user.id, except_session_id=current_session_id)
    else:
        revoke_all_sessions(db, user.id)
    record_audit(
        db,
        actor=user,
        action="auth.logout_all",
        entity_type="user",
        entity_id=user.id,
        details={"keep_current": keep_current},
    )
    db.commit()
    return 0


def list_sessions(db: Session, user: User, *, current_session_id: uuid.UUID | None = None) -> list[dict]:
    rows = list(
        db.scalars(
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utcnow(),
            )
            .order_by(RefreshToken.created_at.desc())
        )
    )
    return [
        {
            "id": row.id,
            "user_agent": row.user_agent,
            "ip_address": row.ip_address,
            "created_at": row.created_at,
            "expires_at": row.expires_at,
            "current": row.id == current_session_id,
        }
        for row in rows
    ]


def revoke_session(db: Session, user: User, session_id: uuid.UUID, *, request=None) -> None:
    row = db.get(RefreshToken, session_id)
    if row is None or row.user_id != user.id:
        raise AuthenticationError("Session not found.", code="session_not_found")
    if row.revoked_at is None:
        row.revoked_at = utcnow()
        record_audit(
            db,
            actor=user,
            action="auth.session_revoked",
            entity_type="refresh_token",
            entity_id=row.id,
            request=request,
        )
        db.commit()


def change_password(
    db: Session,
    *,
    user: User,
    current_password: str,
    new_password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
    request=None,
) -> dict:
    if not verify_password(current_password, user.password_hash):
        raise AuthenticationError("Current password is incorrect.", code="invalid_current_password")
    if verify_password(new_password, user.password_hash):
        raise ValidationError("The new password must be different from the current password.")
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    user.must_change_password = False
    revoke_all_sessions(db, user.id)
    tokens = _issue_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    record_audit(
        db,
        actor=user,
        action="auth.password_changed",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return tokens


def set_password(
    db: Session,
    *,
    user: User,
    new_password: str,
    actor: User | None = None,
    request=None,
    revoke_sessions: bool = True,
) -> None:
    user.password_hash = hash_password(new_password)
    user.password_changed_at = utcnow()
    user.must_change_password = False
    if revoke_sessions:
        revoke_all_sessions(db, user.id)
    record_audit(
        db,
        actor=actor or user,
        action="auth.password_set",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )


def generate_recovery_codes(
    db: Session,
    *,
    user: User,
    actor: User | None = None,
    count: int = RECOVERY_CODE_COUNT,
    request=None,
) -> list[str]:
    """Replace all unused recovery codes with a fresh batch.

    The plaintext list is returned to the caller exactly once; only SHA-256
    digests are persisted.
    """
    db.execute(
        update(RecoveryCode)
        .where(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None))
        .values(used_at=utcnow())
    )
    expires = utcnow() + timedelta(days=RECOVERY_CODE_TTL_DAYS)
    raw_codes: list[str] = []
    for _ in range(count):
        raw = generate_secret_code(prefix="RCV", groups=2, group_size=5)
        raw_codes.append(raw)
        db.add(
            RecoveryCode(
                user_id=user.id,
                code_hash=hash_secret(normalize_secret_code(raw)),
                expires_at=expires,
                created_by_id=(actor or user).id,
            )
        )
    record_audit(
        db,
        actor=actor or user,
        action="auth.recovery_codes_generated",
        entity_type="user",
        entity_id=user.id,
        details={"count": count},
        request=request,
    )
    db.flush()
    return raw_codes


def recover_with_code(
    db: Session,
    *,
    username: str,
    recovery_code: str,
    new_password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
    request=None,
) -> dict:
    """Consume a one-time recovery code and rotate the account password."""
    generic = AuthenticationError(
        "The recovery details are invalid or have expired.", code="invalid_recovery"
    )
    try:
        normalized_username = normalize_username(username)
    except ValidationError:
        raise generic
    user = user_repo.get_by_username(db, normalized_username)
    if user is None or not user.is_active:
        raise generic
    digest = hash_secret(normalize_secret_code(recovery_code))
    row = db.scalar(
        select(RecoveryCode).where(
            RecoveryCode.user_id == user.id,
            RecoveryCode.code_hash == digest,
            RecoveryCode.used_at.is_(None),
        )
    )
    if row is None or ensure_utc(row.expires_at) < utcnow():
        record_audit(
            db,
            actor=user,
            action="auth.recovery_failed",
            entity_type="user",
            entity_id=user.id,
            request=request,
        )
        db.commit()
        raise generic
    if verify_password(new_password, user.password_hash):
        raise ValidationError("The new password must be different from the current password.")

    row.used_at = utcnow()
    set_password(
        db,
        user=user,
        new_password=new_password,
        actor=user,
        request=request,
        revoke_sessions=True,
    )
    codes = generate_recovery_codes(db, user=user, actor=user, request=request)
    tokens = _issue_tokens(db, user, user_agent=user_agent, ip_address=ip_address)
    record_audit(
        db,
        actor=user,
        action="auth.recovery_used",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return {**tokens, "recovery_codes": codes}


def public_token_payload(tokens: dict) -> dict:
    return {key: value for key, value in tokens.items() if not key.startswith("_")}
