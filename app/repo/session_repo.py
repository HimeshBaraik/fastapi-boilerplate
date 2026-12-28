from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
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

    async def get_by_id_for_auth(
    self,
    db: AsyncSession,
    session_id: UUID,
    ) -> UserSession | None:
        statement = select(UserSession).where(UserSession.id == session_id)
        result = await db.execute(statement)
        return result.scalar_one_or_none()

    async def get_active_by_user(
    self,
    db: AsyncSession,
    user_id: UUID,
    now: datetime,
    ) -> list[UserSession]:
        """
        Get all active sessions for a user.
        """
        statement = (
            select(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
                UserSession.absolute_expires_at > now,
            )
            .order_by(UserSession.created_at.desc())
        )

        result = await db.execute(statement)
        return list(result.scalars().all())

    async def revoke_session(
    self,
    db: AsyncSession,
    session_id: UUID,
    user_id: UUID,
    revoked_at: datetime,
    ) -> bool:
        """
        Revoke a session by ID and user ID. A user must never be able to revoke another user's session."""
        statement = select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
        )

        result = await db.execute(statement)
        user_session = result.scalar_one_or_none()

        if not user_session:
            return False

        user_session.revoked_at = revoked_at
        return True

    async def revoke_all_for_user(
    self,
    db: AsyncSession,
    user_id: UUID,
    revoked_at: datetime,
    ) -> None:
        """
        Revoke all active sessions for a user."""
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
        """
        Find a session by ID and lock its database row.
        """

        statement = (
            select(UserSession)
            .where(UserSession.id == session_id)
            .with_for_update()
        )

        result = await db.execute(statement)

        return result.scalar_one_or_none()
