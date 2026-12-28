import hashlib
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """
    Convert a plain-text password into a secure hash.
    """

    return password_hash.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """
    Verify a plain-text password against its stored hash.
    """

    return password_hash.verify(
        plain_password,
        hashed_password,
    )


settings = get_settings()


def _create_token(
    subject: str,
    token_type: str,
    expires_delta: timedelta,
    session_id: str,
    expires_at: datetime | None = None,
) -> str:

    now = datetime.now(timezone.utc)
    expiry = now + expires_delta
    if expires_at is not None:
        expiry = min(expiry, expires_at)

    payload = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid4()),
        "iat": now,
        "exp": expiry,
        "sid": session_id,
    }

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_access_token(
    subject: str,
    session_id: str,
    expires_at: datetime | None = None,
) -> str:

    expires_delta = timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    return _create_token(
        subject=subject,
        token_type="access",
        expires_delta=expires_delta,
        session_id=session_id,
        expires_at=expires_at,
    )


def create_refresh_token(
    subject: str,
    session_id: str,
    expires_at: datetime | None = None,
) -> str:

    expires_delta = timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    return _create_token(
        subject=subject,
        token_type="refresh",
        expires_delta=expires_delta,
        session_id=session_id,
        expires_at=expires_at,
    )


def decode_token(
    token: str,
    expected_type: str,
) -> dict:
    """
    Verify a JWT and validate its token type.
    """

    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={
            "require": ["exp", "iat", "sub", "type", "sid", "jti"],
        },
    )

    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Invalid token type")

    return payload


def decode_token_ids(token: str, expected_type: str) -> tuple[UUID, UUID]:
    payload = decode_token(token, expected_type)
    try:
        return UUID(payload["sub"]), UUID(payload["sid"])
    except (ValueError, TypeError, AttributeError) as exc:
        raise jwt.InvalidTokenError("Invalid user or session ID") from exc


def hash_refresh_token(token: str) -> str:
    """
    Create a SHA-256 hash of a refresh token.
    """
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


