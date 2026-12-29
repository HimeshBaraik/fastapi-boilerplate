from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.exceptions import (
    AccessDeniedError,
    AccountInactiveError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RoleNotFoundError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token_ids,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models.rbac import Role, UserRole
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.models.user_session import UserSession
from app.repo.refresh_token_repo import RefreshTokenRepository
from app.repo.rbac_repo import get_access, list_roles
from app.repo.session_repo import SessionRepository
from app.repo.user_repo import UserRepository
from app.schemas.auth import LoginRequest, SignupRequest

settings = get_settings()


@asynccontextmanager
async def _transaction(db: AsyncSession) -> AsyncIterator[None]:
    """Include any transaction already started by the request's auth dependency."""
    try:
        yield
        await db.commit()
    except Exception:
        await db.rollback()
        raise


def _session_expiry(now: datetime, absolute_expires_at: datetime) -> datetime:
    return min(
        now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        absolute_expires_at,
    )


class AuthService:
    def __init__(self):
        self.user_repository = UserRepository()
        self.session_repository = SessionRepository()
        self.refresh_token_repository = RefreshTokenRepository()

    async def signup(self, db: AsyncSession, payload: SignupRequest) -> User:
        email = payload.email.strip().lower()
        username = payload.username.strip().lower()
        async with _transaction(db):
            if await self.user_repository.get_by_email(db, email):
                raise UserAlreadyExistsError("An account with this email already exists.")
            if await self.user_repository.get_by_username(db, username):
                raise UserAlreadyExistsError("This username is already taken.")

            user_data = payload.model_dump(exclude={"password"})
            user_data.update(
                email=email,
                username=username,
                phone_number=(payload.phone_number or "").strip() or None,
                hashed_password=await run_in_threadpool(hash_password, payload.password),
            )
            try:
                user = await self.user_repository.create(db, user_data)
            except IntegrityError as exc:
                # Unique constraints also cover simultaneous signups and duplicate phones.
                raise UserAlreadyExistsError(
                    "An account with these details already exists."
                ) from exc
            db.add(UserRole(user_id=user.id, role="user"))
        return user

    async def list_roles(self, db: AsyncSession) -> dict[str, list[str]]:
        return await list_roles(db)

    async def get_user_access(
        self, db: AsyncSession, user_id: UUID
    ) -> dict[str, list[str]]:
        if await self.user_repository.get_by_id(db, user_id) is None:
            raise UserNotFoundError("User not found")
        return await get_access(db, user_id)

    async def change_role(
        self, db: AsyncSession, actor_id: UUID, user_id: UUID, role: str, *, grant: bool
    ) -> dict[str, list[str]]:
        if actor_id == user_id or role == "user":
            raise AccessDeniedError("Cannot change your own roles or the baseline role")

        async with _transaction(db):
            # Serialize changes and recheck authority after waiting for another admin.
            await db.get(Role, "admin", with_for_update=True)
            actor = await get_access(db, actor_id)
            if "admin" not in actor["roles"] or "roles:manage" not in actor["permissions"]:
                raise AccessDeniedError("Cannot manage roles")
            if await db.get(Role, role) is None:
                raise RoleNotFoundError("Role not found")
            if await self.user_repository.get_by_id(db, user_id) is None:
                raise UserNotFoundError("User not found")

            assignment = await db.get(UserRole, (user_id, role))
            if grant and assignment is None:
                db.add(UserRole(user_id=user_id, role=role))
            elif not grant and assignment is not None:
                await db.delete(assignment)
            return await get_access(db, user_id)

    async def verify_credentials(self, db: AsyncSession, payload: LoginRequest) -> User:
        user = await self.user_repository.get_by_email(db, payload.email.strip().lower())
        if user is None or not await run_in_threadpool(
            verify_password, payload.password, user.hashed_password
        ):
            raise InvalidCredentialsError("Invalid email or password")
        if not user.is_active:
            raise AccountInactiveError("This account is inactive")
        return user

    async def _issue_tokens(
        self, db: AsyncSession, session: UserSession
    ) -> tuple[dict[str, str], RefreshToken]:
        subject, session_id = str(session.user_id), str(session.id)
        access = create_access_token(subject, session_id, expires_at=session.expires_at)
        refresh = create_refresh_token(subject, session_id, expires_at=session.expires_at)
        record = await self.refresh_token_repository.create(
            db=db,
            session_id=session.id,
            token_hash=hash_refresh_token(refresh),
            expires_at=session.expires_at,
        )
        return {
            "access_token": access,
            "refresh_token": refresh,
            "token_type": "bearer",
        }, record

    async def login(
        self,
        db: AsyncSession,
        payload: LoginRequest,
        device_name: str | None = None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> dict:
        async with _transaction(db):
            user = await self.verify_credentials(db, payload)
            now = datetime.now(UTC)
            deadline = now + timedelta(days=settings.SESSION_ABSOLUTE_EXPIRE_DAYS)
            session = await self.session_repository.create(
                db=db,
                user_id=user.id,
                expires_at=_session_expiry(now, deadline),
                absolute_expires_at=deadline,
                device_name=device_name or payload.device_name,
                user_agent=user_agent,
                ip_address=ip_address,
            )
            tokens, _ = await self._issue_tokens(db, session)
        return {"user": user, **tokens}

    async def refresh_tokens(
        self, db: AsyncSession, refresh_token: str
    ) -> dict[str, str]:
        invalid = InvalidRefreshTokenError("Invalid or expired refresh token")
        try:
            user_id, session_id = decode_token_ids(refresh_token, "refresh")
        except jwt.InvalidTokenError as exc:
            raise invalid from exc

        async with _transaction(db):
            # Lock in the same order as logout: session first, then its tokens.
            session = await self.session_repository.get_by_id(db, session_id)
            if not session or session.user_id != user_id or session.revoked_at is not None:
                raise invalid

            stored = await self.refresh_token_repository.get_by_hash(
                db, hash_refresh_token(refresh_token)
            )
            if not stored or stored.session_id != session_id:
                raise invalid

            now = datetime.now(UTC)
            if stored.used_at is not None:
                session.revoked_at = now
                await self.refresh_token_repository.revoke_all_for_session(
                    db, session_id, now
                )
            else:
                if (
                    stored.revoked_at is not None
                    or stored.expires_at <= now
                    or session.expires_at <= now
                    or session.absolute_expires_at <= now
                ):
                    raise invalid
                user = await self.user_repository.get_by_id(db, user_id)
                if not user or not user.is_active:
                    raise invalid

                session.expires_at = _session_expiry(now, session.absolute_expires_at)
                session.last_used_at = now
                tokens, replacement = await self._issue_tokens(db, session)
                stored.used_at = now
                stored.revoked_at = now
                stored.replaced_by_id = replacement.id
                return tokens

        # Commit the revocation before reporting replay to the caller.
        raise InvalidRefreshTokenError("Refresh token reuse detected. Session revoked.")

    async def get_active_sessions(
        self, db: AsyncSession, user_id: UUID
    ) -> list[UserSession]:
        return await self.session_repository.get_active_by_user(db, user_id, datetime.now(UTC))

    async def logout(self, db: AsyncSession, user_id: UUID, session_id: UUID) -> bool:
        return await self.revoke_session(db, user_id, session_id)

    async def revoke_session(
        self, db: AsyncSession, user_id: UUID, session_id: UUID
    ) -> bool:
        now = datetime.now(UTC)
        async with _transaction(db):
            revoked = await self.session_repository.revoke_session(
                db=db, user_id=user_id, session_id=session_id, revoked_at=now
            )
            if revoked:
                await self.refresh_token_repository.revoke_all_for_session(
                    db, session_id, now
                )
            return revoked

    async def logout_all(self, db: AsyncSession, user_id: UUID) -> None:
        now = datetime.now(UTC)
        async with _transaction(db):
            await self.session_repository.revoke_all_for_user(db, user_id, now)
            await self.refresh_token_repository.revoke_all_for_user(db, user_id, now)


auth_service = AuthService()
