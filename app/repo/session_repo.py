from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.user_session import UserSession


class SessionRepository:
    async def create(
        self,
        db: AsyncSession,
        user_id: UUID,
        expires_at: datetime,
        absolute_expires_at: datetime,
        device_name: str | None = None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> UserSession:
        session = UserSession(
            user_id=user_id,
            expires_at=expires_at,
            absolute_expires_at=absolute_expires_at,
            device_name=device_name,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        db.add(session)
        await db.flush()
        return session

    @staticmethod
    def _active_for_user(user_id: UUID, now: datetime):
        return (
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            UserSession.absolute_expires_at > now,
        )

    async def get_authenticated_user(
        self,
        db: AsyncSession,
        user_id: UUID,
        session_id: UUID,
        now: datetime,
    ) -> User | None:
        statement = (
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                User.is_active.is_(True),
                UserSession.id == session_id,
                *self._active_for_user(user_id, now),
            )
        )
        return await db.scalar(statement)

    async def get_active_by_user(
        self,
        db: AsyncSession,
        user_id: UUID,
        now: datetime,
    ) -> list[UserSession]:
        statement = (
            select(UserSession)
            .where(*self._active_for_user(user_id, now))
            .order_by(UserSession.created_at.desc())
        )
        return list(await db.scalars(statement))

    async def revoke_session(
        self,
        db: AsyncSession,
        session_id: UUID,
        user_id: UUID,
        revoked_at: datetime,
    ) -> bool:
        statement = (
            update(UserSession)
            .where(
                UserSession.id == session_id,
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
            .returning(UserSession.id)
        )
        return await db.scalar(statement) is not None

    async def revoke_all_for_user(
        self,
        db: AsyncSession,
        user_id: UUID,
        revoked_at: datetime,
    ) -> None:
        statement = (
            update(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        await db.execute(statement)

    async def get_by_id(
        self,
        db: AsyncSession,
        session_id: UUID,
    ) -> UserSession | None:
        """Lock the session for refresh token rotation."""
        statement = (
            select(UserSession)
            .where(UserSession.id == session_id)
            .with_for_update()
        )
        return await db.scalar(statement)
