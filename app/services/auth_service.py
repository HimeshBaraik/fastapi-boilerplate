from datetime import datetime, timedelta, timezone
import jwt
from uuid import UUID, uuid4
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidRefreshTokenError


from app.core.security import (
    decode_token,
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    hash_refresh_token,
)
from app.repo.user_repo import UserRepository
from app.repo.session_repo import SessionRepository
from app.repo.refresh_token_repo import RefreshTokenRepository
from app.schemas.auth import SignupRequest, LoginRequest


from app.models.user import User
from app.core.exceptions import (
    UserAlreadyExistsError,
    InvalidCredentialsError,
    AccountInactiveError,
)

settings = get_settings()

class AuthService:

    def __init__(self):
        self.user_repository = UserRepository()
        self.session_repository = SessionRepository()
        self.refresh_token_repository = RefreshTokenRepository()

    async def signup(
        self,
        db: AsyncSession,
        payload: SignupRequest,
    ):
        # 1. Normalize input
        email = str(payload.email).strip().lower()
        username = payload.username.strip().lower()

        # 2. Check duplicate email
        existing_user = await self.user_repository.get_by_email(
            db=db,
            email=email,
        )

        if existing_user:
            raise UserAlreadyExistsError(
                "An account with this email already exists."
            )

        # 3. Check duplicate username
        existing_user = await self.user_repository.get_by_username(
            db=db,
            username=username,
        )

        if existing_user:
            raise UserAlreadyExistsError(
                "This username is already taken."
            )

        # 4. Hash password
        hashed_password = hash_password(payload.password)

        # 5. Prepare user data
        user_data = payload.model_dump(exclude={"password"})

        user_data["email"] = email
        user_data["username"] = username
        user_data["hashed_password"] = hashed_password

        # Normalize optional phone number
        if user_data["phone_number"]:
            user_data["phone_number"] = user_data["phone_number"].strip()

        # 6. Create user and commit transaction
        try:
            user = await self.user_repository.create(
                db=db,
                user_data=user_data,
            )

            await db.commit()
            await db.refresh(user)

            return user

        except IntegrityError:
            await db.rollback()

            raise UserAlreadyExistsError(
                "An account with these details already exists."
            )

    async def verify_credentials(
    self,
    db: AsyncSession,
    payload: LoginRequest,
    ) -> User:

        # 1. Normalize email
        email = str(payload.email).strip().lower()

        # 2. Find user by email
        user = await self.user_repository.get_by_email(
            db=db,
            email=email,
        )

        # 3. Check whether user exists
        if not user:
            raise InvalidCredentialsError("Invalid email or password")

        # 4. Verify submitted password against stored hash
        is_password_valid = verify_password(
            plain_password=payload.password,
            hashed_password=user.hashed_password,
        )

        if not is_password_valid:
            raise InvalidCredentialsError("Invalid email or password")

        # 5. Check whether account is active
        if not user.is_active:
            raise AccountInactiveError("This account is inactive")

        return user

    async def login(
        self,
        db: AsyncSession,
        payload: LoginRequest,
        device_name: str | None = None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ):
        # 1. Verify email and password
        user = await self.verify_credentials(
            db=db,
            payload=payload,
        )

        # 2. Calculate session expiry times
        now = datetime.now(timezone.utc)

        refresh_expires_at = now + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        )

        absolute_expires_at = now + timedelta(
            days=settings.SESSION_ABSOLUTE_EXPIRE_DAYS
        )

        # 3. Create a database session
        try:
            user_session = await self.session_repository.create(
                db=db,
                user_id=user.id,
                expires_at=refresh_expires_at,
                absolute_expires_at=absolute_expires_at,
                device_name=device_name,
                user_agent=user_agent,
                ip_address=ip_address,
            )

            # 4. Generate access token
            access_token = create_access_token(
                subject=str(user.id),
                session_id=str(user_session.id),
            )

            # 5. Generate refresh token
            refresh_token = create_refresh_token(
                subject=str(user.id),
                session_id=str(user_session.id),
            )

            # 6. Hash the refresh token
            token_hash = hash_refresh_token(refresh_token)

            # 7. Save refresh token record
            await self.refresh_token_repository.create(
                db=db,
                session_id=user_session.id,
                token_hash=token_hash,
                expires_at=refresh_expires_at,
            )

            # 8. Commit both database records
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        # 9. Return login result
        return {
            "user": user,
            "access_token": access_token,
            "refresh_token": refresh_token,
        }

    async def refresh_tokens(
    self,
    db: AsyncSession,
    refresh_token: str,
    ):
        # 1. Decode and validate the refresh JWT
        try:
            payload = decode_token(
                token=refresh_token,
                expected_type="refresh",
            )

            user_id = UUID(payload["sub"])
            session_id = UUID(payload["sid"])

        except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
            raise InvalidRefreshTokenError("Refresh token not found or already used/revoked")

        # 2. Hash the received refresh token
        token_hash = hash_refresh_token(refresh_token)

        now = datetime.now(timezone.utc)

        # 3. Find and lock the refresh-token record
        stored_token = await self.refresh_token_repository.get_by_hash(
            db=db,
            token_hash=token_hash,
        )

        if not stored_token:
            raise InvalidRefreshTokenError("Refresh token not found or already used/revoked")

        # 4. Find and lock the associated session
        user_session = await self.session_repository.get_by_id(
            db=db,
            session_id=session_id,
        )

        if not user_session:
            raise InvalidRefreshTokenError("Refresh token not found or already used/revoked")

        # 5. Verify that this token belongs to the correct user/session
        if (
            stored_token.session_id != session_id
            or user_session.user_id != user_id
        ):
            raise InvalidRefreshTokenError("Refresh token not found or already used/revoked")

        # 6. Detect reuse of an already-used refresh token
        if stored_token.used_at is not None:
            user_session.revoked_at = now

            await self.refresh_token_repository.revoke_all_for_session(
                db=db,
                session_id=session_id,
                revoked_at=now,
            )

            await db.commit()

            raise InvalidRefreshTokenError(
                "Refresh token reuse detected. Session revoked."
            )

        # 7. Validate token and session status
        if (
            stored_token.revoked_at is not None
            or stored_token.expires_at <= now
            or user_session.revoked_at is not None
            or user_session.expires_at <= now
            or user_session.absolute_expires_at <= now
        ):
            raise InvalidRefreshTokenError()

        # 8. Calculate the next inactivity expiry.
        # Never extend beyond the absolute session expiry.
        new_expires_at = min(
            now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            user_session.absolute_expires_at,
        )

        try:
            # 9. Generate new tokens for the same session
            new_access_token = create_access_token(
                subject=str(user_id),
                session_id=str(session_id),
            )

            new_refresh_token = create_refresh_token(
                subject=str(user_id),
                session_id=str(session_id),
            )

            # 10. Save the new refresh token hash
            new_token_record = await self.refresh_token_repository.create(
                db=db,
                session_id=session_id,
                token_hash=hash_refresh_token(new_refresh_token),
                expires_at=new_expires_at,
            )

            # 11. Invalidate the old refresh token
            self.refresh_token_repository.mark_as_used(
                refresh_token=stored_token,
                used_at=now,
            )

            self.refresh_token_repository.revoke(
                refresh_token=stored_token,
                revoked_at=now,
            )

            # 12. Link the old token to the new token
            self.refresh_token_repository.set_replaced_by(
                refresh_token=stored_token,
                new_token_id=new_token_record.id,
            )

            # 13. Update session activity
            user_session.expires_at = new_expires_at
            user_session.last_used_at = now

            # 14. Commit all changes together
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        # 15. Return the new tokens
        return {
            "access_token": new_access_token,
            "refresh_token": new_refresh_token,
            "token_type": "bearer",
        }

    async def get_active_sessions(
    self,
    db: AsyncSession,
    user_id: UUID,
    ):
        now = datetime.now(timezone.utc)

        return await self.session_repository.get_active_by_user(
            db=db,
            user_id=user_id,
            now=now,
        )