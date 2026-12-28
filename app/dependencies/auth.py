from datetime import datetime, timezone
from typing import NamedTuple
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token_ids
from app.db.session import get_db
from app.models.user import User
from app.repo.session_repo import SessionRepository

bearer = HTTPBearer(bearerFormat="JWT")
session_repository = SessionRepository()


class AuthenticatedSession(NamedTuple):
    user: User
    session_id: UUID


async def get_authenticated_session(
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedSession:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        user_id, session_id = decode_token_ids(credentials.credentials, "access")
    except jwt.InvalidTokenError as exc:
        raise unauthorized from exc

    user = await session_repository.get_authenticated_user(
        db, user_id, session_id, datetime.now(timezone.utc)
    )
    if user is None:
        raise unauthorized

    return AuthenticatedSession(user, session_id)


def get_current_user(
    session: AuthenticatedSession = Depends(get_authenticated_session),
) -> User:
    return session.user


def get_current_user_id(user: User = Depends(get_current_user)) -> str:
    return str(user.id)


def get_current_session_id(
    session: AuthenticatedSession = Depends(get_authenticated_session),
) -> UUID:
    return session.session_id
