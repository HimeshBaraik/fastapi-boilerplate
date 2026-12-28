from uuid import uuid4
import hashlib
from uuid import UUID
from pwdlib import PasswordHash
from datetime import datetime, timedelta, timezone
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

from app.core.exceptions import InvalidRefreshTokenError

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
    session_id: str | None = None,
) -> str:

    now = datetime.now(timezone.utc)

    payload = {
        "sub": subject,
        "type": token_type,
        "jti": str(uuid4()),
        "iat": now,
        "exp": now + expires_delta,
    }

    if session_id:
        payload["sid"] = session_id

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def create_access_token(
    subject: str,
    session_id: str,
) -> str:

    expires_delta = timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    return _create_token(
        subject=subject,
        token_type="access",
        expires_delta=expires_delta,
        session_id=session_id,
    )


def create_refresh_token(
    subject: str,
    session_id: str,
) -> str:

    expires_delta = timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    return _create_token(
        subject=subject,
        token_type="refresh",
        expires_delta=expires_delta,
        session_id=session_id,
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
            "require": ["exp", "iat", "sub", "type"],
        },
    )

    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Invalid token type")

    return payload

def hash_refresh_token(token: str) -> str:
    """
    Create a SHA-256 hash of a refresh token.
    """
    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()


