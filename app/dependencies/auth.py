
import jwt
from datetime import datetime, timezone
from app.repo.user_repo import UserRepository
from app.repo.session_repo import SessionRepository
from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login"
)

user_repository = UserRepository()
session_repository = SessionRepository()


def _get_token_subject(
    token: str,
    expected_type: str,
) -> str:
    """
    Validate a JWT and extract the user ID (subject).
    """

    try:
        payload = decode_token(
            token=token,
            expected_type=expected_type,
        )

        user_id = payload.get("sub")

        if not user_id:
            raise jwt.InvalidTokenError("Missing subject")

        return user_id

    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )


def get_current_user_id(
    token: str = Depends(oauth2_scheme),
) -> str:
    """
    Extract and validate the access token.
    Return the authenticated user's ID.
    """

    return _get_token_subject(
        token=token,
        expected_type="access",
    )


def get_current_user_id_from_refresh_token(
    token: str = Depends(oauth2_scheme),
) -> str:
    """
    Extract and validate the refresh token.
    Return the authenticated user's ID.
    """

    return _get_token_subject(
        token=token,
        expected_type="refresh",
    )

async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:

    try:
        payload = decode_token(token=token, expected_type="access")

        user_id = UUID(payload["sub"])
        session_id = UUID(payload["sid"])

    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = await user_repository.get_by_id(db=db, user_id=user_id)

    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_session = await session_repository.get_by_id_for_auth(
        db=db,
        session_id=session_id,
    )

    now = datetime.now(timezone.utc)

    if (
        not user_session
        or user_session.user_id != user.id
        or user_session.revoked_at is not None
        or user_session.expires_at <= now
        or user_session.absolute_expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or expired",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def get_current_session_id(
    token: str = Depends(oauth2_scheme),
) -> UUID:
    try:
        payload = decode_token(
            token=token,
            expected_type="access",
        )
        return UUID(payload["sid"])

    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
