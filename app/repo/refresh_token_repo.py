from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken
from app.models.user_session import UserSession


class RefreshTokenRepository:
    async def create(
        self,
        db: AsyncSession,
        session_id: UUID,
        token_hash: str,
        expires_at: datetime,
    ) -> RefreshToken:
        refresh_token = RefreshToken(
            session_id=session_id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
        db.add(refresh_token)
        await db.flush()
        return refresh_token

    async def get_by_hash(
        self,
        db: AsyncSession,
        token_hash: str,
    ) -> RefreshToken | None:
        statement = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )
        return await db.scalar(statement)

    async def revoke_all_for_user(
        self,
        db: AsyncSession,
        user_id: UUID,
        revoked_at: datetime,
    ) -> None:
        # Exclude new sessions created concurrently with logout-all.
        sessions = select(UserSession.id).where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_not(None),
        )
        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.session_id.in_(sessions),
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        await db.execute(statement)

    async def revoke_all_for_session(
        self,
        db: AsyncSession,
        session_id: UUID,
        revoked_at: datetime,
    ) -> None:
        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.session_id == session_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
        await db.execute(statement)
