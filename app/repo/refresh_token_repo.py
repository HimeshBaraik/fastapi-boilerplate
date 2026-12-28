from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from app.models.user_session import UserSession
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken

class RefreshTokenRepository:

    # Keep your existing create() method here.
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
        """
        Find a refresh token by its hash and lock its database row.
        """

        statement = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update()
        )

        result = await db.execute(statement)

        return result.scalar_one_or_none()

    def mark_as_used(
        self,
        refresh_token: RefreshToken,
        used_at: datetime,
    ) -> None:
        """Record when this refresh token was used."""

        refresh_token.used_at = used_at

    async def revoke_all_for_user(
    self,
    db: AsyncSession,
    user_id: UUID,
    revoked_at: datetime,
    ) -> None:
        """
        Revoke every refresh token belonging to a user."""
        statement = (
            update(RefreshToken)
            .where(
                RefreshToken.session_id.in_(
                    select(UserSession.id).where(
                        UserSession.user_id == user_id
                    )
                ),
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )

        await db.execute(statement)

    def revoke(
        self,
        refresh_token: RefreshToken,
        revoked_at: datetime,
    ) -> None:
        """Invalidate this refresh token."""

        refresh_token.revoked_at = revoked_at

    async def logout(
    self,
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
    ) -> bool:
        """Logout from current device"""
        now = datetime.now(timezone.utc)

        try:
            revoked = await self.session_repository.revoke_session(
                db=db,
                session_id=session_id,
                user_id=user_id,
                revoked_at=now,
            )

            if not revoked:
                await db.rollback()
                return False

            await self.refresh_token_repository.revoke_all_for_session(
                db=db,
                session_id=session_id,
                revoked_at=now,
            )

            await db.commit()
            return True

        except Exception:
            await db.rollback()
            raise

    async def logout_all(
    self,
    db: AsyncSession,
    user_id: UUID,
    ) -> None:
        """Logout from all devices"""
        now = datetime.now(timezone.utc)

        try:
            await self.session_repository.revoke_all_for_user(
                db=db,
                user_id=user_id,
                revoked_at=now,
            )

            await self.refresh_token_repository.revoke_all_for_user(
                db=db,
                user_id=user_id,
                revoked_at=now,
            )

            await db.commit()

        except Exception:
            await db.rollback()
            raise
    
    def set_replaced_by(
        self,
        refresh_token: RefreshToken,
        new_token_id: UUID,
    ) -> None:
        """Link the old token to its replacement."""

        refresh_token.replaced_by_id = new_token_id

    async def revoke_session(
    self,
    db: AsyncSession,
    user_id: UUID,
    session_id: UUID,
    ) -> bool:
        """
        Revoke a specific device.
        """
        return await self.logout(
            db=db,
            user_id=user_id,
            session_id=session_id,
        )
    
    async def revoke_all_for_session(
        self,
        db: AsyncSession,
        session_id: UUID,
        revoked_at: datetime,
    ) -> None:
        """
        Revoke every refresh token belonging to a session.
        """

        statement = (
            update(RefreshToken)
            .where(RefreshToken.session_id == session_id)
            .values(revoked_at=revoked_at)
        )

        await db.execute(statement)
