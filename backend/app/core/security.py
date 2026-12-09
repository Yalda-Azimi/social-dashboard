"""Security primitives: password hashing and JWT token handling."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

_password_hash = PasswordHash.recommended()  # Argon2id


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_secret(raw: str) -> str:
    """Hash invitation / recovery codes before persistence."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Crockford-style alphabet avoids visually ambiguous characters (I, L, O, U).
_CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def generate_secret_code(prefix: str = "EDU", groups: int = 4, group_size: int = 4) -> str:
    """Return a high-entropy, human-typable code such as ``EDU-7K2M-...``."""
    chunks = [
        "".join(secrets.choice(_CODE_ALPHABET) for _ in range(group_size))
        for _ in range(groups)
    ]
    return "-".join([prefix, *chunks])


def normalize_secret_code(raw: str) -> str:
    """Normalise user input before hashing (case, spaces, dashes)."""
    cleaned = "".join(char for char in (raw or "").upper() if char.isalnum())
    return cleaned


def _create_token(
    subject: uuid.UUID,
    role: str,
    token_type: str,
    expires_delta: timedelta,
    *,
    session_id: uuid.UUID | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "type": token_type,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + expires_delta,
        "iss": "edubridge",
    }
    if session_id is not None:
        payload["sid"] = str(session_id)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_access_token(
    user_id: uuid.UUID, role: str, *, session_id: uuid.UUID | None = None
) -> str:
    return _create_token(
        user_id,
        role,
        "access",
        timedelta(minutes=settings.access_token_minutes),
        session_id=session_id,
    )


def create_refresh_token(
    user_id: uuid.UUID, role: str, *, session_id: uuid.UUID | None = None
) -> str:
    return _create_token(
        user_id,
        role,
        "refresh",
        timedelta(days=settings.refresh_token_days),
        session_id=session_id,
    )


def decode_token(raw_token: str) -> dict[str, Any]:
    """Decode and validate a JWT.  Raises ``jwt.InvalidTokenError``."""
    return jwt.decode(
        raw_token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        issuer="edubridge",
        options={"require": ["exp", "sub", "type", "jti"]},
    )


def access_token_expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)


def refresh_token_expires_at() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days)
