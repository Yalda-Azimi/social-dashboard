"""Authentication, activation, recovery and session endpoints."""
from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, get_optional_user
from app.core.errors import AuthenticationError
from app.core.rate_limit import limiter, rate_limit
from app.core.time import now_utc
from app.models import Role, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    RecoveryCodes,
    RecoveryRequest,
    RecoveryResponse,
    RefreshRequest,
    RegenerateRecoveryCodesRequest,
    SessionList,
    TokenPair,
    UserOut,
)
from app.schemas.common import Message
from app.schemas.invitations import (
    ActivationRequest,
    ActivationResponse,
    ResetPasswordRequest,
)
from app.services import auth_service, invitation_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _metadata(request: Request) -> dict:
    return {
        "user_agent": request.headers.get("user-agent"),
        "ip_address": request.client.host if request.client else None,
    }


def _current_session_id(request: Request) -> uuid.UUID | None:
    value = getattr(request.state, "session_id", None)
    return value if isinstance(value, uuid.UUID) else None


@router.post(
    "/login",
    response_model=TokenPair,
    summary="Sign in with a username and receive an access/refresh token pair",
    dependencies=[Depends(rate_limit("login", settings.login_rate_limit_per_minute))],
)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    identifier = (payload.username or payload.email or "").strip().lower()
    # Per-account throttle in addition to the per-IP dependency above.  This is
    # deliberately a sliding window rather than a permanent lockout, so an
    # attacker cannot lock a real user out forever.
    limiter.check(f"login-account:{identifier}", limit=max(5, settings.login_rate_limit_per_minute // 2))
    tokens = auth_service.login(
        db,
        username=payload.username,
        email=payload.email,
        password=payload.password,
        request=request,
        **_metadata(request),
    )
    return auth_service.public_token_payload(tokens)


@router.post(
    "/activate",
    response_model=ActivationResponse,
    status_code=201,
    summary="Create a student or parent account from a single-use invitation",
    dependencies=[Depends(rate_limit("activate", settings.sensitive_rate_limit_per_minute))],
)
def activate(payload: ActivationRequest, request: Request, db: Session = Depends(get_db)):
    result = invitation_service.activate_enrollment(
        db, payload=payload, request=request, **_metadata(request)
    )
    result["enrollment_type"] = result["enrollment_type"].value
    return auth_service.public_token_payload(result)


@router.post(
    "/reset-password",
    response_model=ActivationResponse,
    summary="Set a new password using an administrator-issued reset invitation",
    dependencies=[Depends(rate_limit("reset-password", settings.sensitive_rate_limit_per_minute))],
)
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    result = invitation_service.reset_password_with_invitation(
        db, payload=payload, request=request, **_metadata(request)
    )
    result["enrollment_type"] = result["enrollment_type"].value
    return auth_service.public_token_payload(result)


@router.post(
    "/recover",
    response_model=RecoveryResponse,
    summary="Recover an account with a one-time recovery code",
    dependencies=[Depends(rate_limit("recover", settings.sensitive_rate_limit_per_minute))],
)
def recover(payload: RecoveryRequest, request: Request, db: Session = Depends(get_db)):
    result = auth_service.recover_with_code(
        db,
        username=payload.username,
        recovery_code=payload.recovery_code,
        new_password=payload.new_password,
        request=request,
        **_metadata(request),
    )
    return auth_service.public_token_payload(result)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Rotate a refresh token",
    dependencies=[Depends(rate_limit("refresh", settings.sensitive_rate_limit_per_minute * 3))],
)
def refresh(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    tokens = auth_service.refresh_session(
        db, refresh_token=payload.refresh_token, **_metadata(request)
    )
    return auth_service.public_token_payload(tokens)


@router.post("/logout", response_model=Message, summary="Revoke a refresh token or all sessions")
def logout(
    payload: LogoutRequest,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    # Logout stays idempotent: it succeeds even if the access token expired or
    # the session was already revoked by refresh-token reuse detection.
    if payload.all_sessions:
        target = user or auth_service.refresh_token_owner(db, payload.refresh_token)
        if target is not None:
            auth_service.logout_all(
                db,
                user=target,
                keep_current=False,
                current_session_id=_current_session_id(request),
            )
    auth_service.logout(db, refresh_token=payload.refresh_token, actor=user)
    return {"message": "Signed out."}


@router.get("/sessions", response_model=SessionList, summary="List active sessions/devices")
def sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = auth_service.list_sessions(
        db, user, current_session_id=_current_session_id(request)
    )
    return {"items": items, "total": len(items)}


@router.delete(
    "/sessions/{session_id}",
    response_model=Message,
    summary="Revoke one session/device",
)
def revoke_session(
    session_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    auth_service.revoke_session(db, user, session_id, request=request)
    return {"message": "Session revoked."}


@router.post(
    "/change-password",
    response_model=TokenPair,
    summary="Change the current user's password and rotate sessions",
)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tokens = auth_service.change_password(
        db,
        user=user,
        current_password=payload.current_password,
        new_password=payload.new_password,
        request=request,
        **_metadata(request),
    )
    return auth_service.public_token_payload(tokens)


@router.post(
    "/recovery-codes",
    response_model=RecoveryCodes,
    summary="Replace and reveal a fresh batch of one-time recovery codes",
)
def regenerate_recovery_codes(
    payload: RegenerateRecoveryCodesRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.core.security import verify_password

    if not verify_password(payload.current_password, user.password_hash):
        raise AuthenticationError("Current password is incorrect.", code="invalid_current_password")
    codes = auth_service.generate_recovery_codes(db, user=user, actor=user, request=request)
    db.commit()
    return {
        "recovery_codes": codes,
        "expires_at": now_utc() + timedelta(days=auth_service.RECOVERY_CODE_TTL_DAYS),
    }


@router.get("/me", response_model=UserOut, summary="Current authenticated account")
def me(user: User = Depends(get_current_user)):
    return user
