"""Authentication and authorization dependencies."""
from __future__ import annotations

import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AuthenticationError, ForbiddenError
from app.core.security import decode_token
from app.models import Role, User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Authentication is required.", code="not_authenticated")
    try:
        payload = decode_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Your session has expired. Please sign in again.", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid authentication token.", code="invalid_token") from exc

    if payload.get("type") != "access":
        raise AuthenticationError("Invalid token type.", code="invalid_token_type")
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError) as exc:
        raise AuthenticationError("Invalid authentication token.", code="invalid_token") from exc

    request.state.token_payload = payload
    try:
        request.state.session_id = uuid.UUID(payload["sid"]) if payload.get("sid") else None
    except (TypeError, ValueError):
        request.state.session_id = None

    user = db.get(User, user_id)
    if user is None:
        raise AuthenticationError("Account no longer exists.", code="account_missing")
    if not user.is_active:
        raise ForbiddenError("This account has been deactivated.", code="account_disabled")
    return user


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Resolve the bearer token when present, but never require it.

    Used by endpoints such as logout that must stay idempotent even after the
    access token has expired or the session has already been revoked.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        return None
    try:
        payload = decode_token(credentials.credentials)
    except jwt.InvalidTokenError:
        return None
    if payload.get("type") != "access":
        return None
    try:
        user_id = uuid.UUID(payload["sub"])
    except (KeyError, ValueError):
        return None

    request.state.token_payload = payload
    try:
        request.state.session_id = uuid.UUID(payload["sid"]) if payload.get("sid") else None
    except (TypeError, ValueError):
        request.state.session_id = None

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


def require_roles(*roles: Role) -> Callable[..., User]:
    allowed = set(roles)

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed:
            raise ForbiddenError("You do not have permission to perform this action.")
        return user

    return dependency


require_admin = require_roles(Role.ADMIN)
require_consultant = require_roles(Role.CONSULTANT)
require_student = require_roles(Role.STUDENT)
require_parent = require_roles(Role.PARENT)
require_consultant_or_admin = require_roles(Role.CONSULTANT, Role.ADMIN)
require_staff = require_roles(Role.CONSULTANT, Role.ADMIN)
