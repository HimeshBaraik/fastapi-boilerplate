"""Exercise the FastAPI auth routes against a fresh, in-memory database per test."""

import os
from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import event, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm.attributes import set_committed_value

with patch.dict(
    os.environ,
    DATABASE_URL="postgresql+asyncpg://unused.invalid/test",
    JWT_SECRET_KEY="auth-tests-only-0123456789abcdef0123456789abcdef",
    JWT_ALGORITHM="HS256",
    ACCESS_TOKEN_EXPIRE_MINUTES="15",
    REFRESH_TOKEN_EXPIRE_DAYS="7",
    SESSION_ABSOLUTE_EXPIRE_DAYS="90",
    API_V1_PREFIX="/api/v1",
), patch("app.core.logging.setup_logging"):
    from app.main import app

from app.core.security import create_access_token, decode_token, hash_refresh_token
from app.db.base import Base
from app.db.session import get_db
from app.models import RefreshToken, User, UserSession
from app.services.auth_service import auth_service


def restore_utc(session, instance):
    # SQLite drops timezone information on read. PostgreSQL returns aware values.
    for name, value in vars(instance).items():
        if isinstance(value, datetime) and value.tzinfo is None:
            set_committed_value(instance, name, value.replace(tzinfo=UTC))


class AuthTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_async_engine("sqlite+aiosqlite://")
        self.addAsyncCleanup(engine.dispose)
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.db = async_sessionmaker(engine, expire_on_commit=False)

        async def test_db():
            async with self.db() as db:
                event.listen(db.sync_session, "loaded_as_persistent", restore_utc)
                yield db

        self.enterContext(patch.dict(app.dependency_overrides, {get_db: test_db}))
        self.client = await self.enterAsyncContext(
            AsyncClient(
                transport=ASGITransport(app=app),
                base_url="http://test/api/v1/auth/",
            )
        )
        self.credentials = {"email": "Alice@example.com", "password": "test-password"}
        self.signup = {"first_name": "Alice", "username": "Alice", **self.credentials}
        self.user = await self.request("POST", "signup", json=self.signup, status=201)

    async def request(self, method, path, *, token=None, status=200, **kwargs):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = await self.client.request(method, path, headers=headers, **kwargs)
        self.assertEqual(response.status_code, status, response.text)
        return response.json().get("data")

    async def login(self, **extra):
        return await self.request("POST", "login", json={**self.credentials, **extra})

    async def refresh(self, token, status=200):
        return await self.request(
            "POST", "refresh", json={"refresh_token": token}, status=status
        )

    async def assert_invalidated(self, tokens):
        await self.request("GET", "sessions", token=tokens["access_token"], status=401)
        await self.refresh(tokens["refresh_token"], status=401)

    async def test_signup_login_and_credentials(self):
        self.assertEqual(self.user["email"], "alice@example.com")
        self.assertEqual(self.user["username"], "alice")
        self.assertNotIn("hashed_password", self.user)
        for change in ({"username": "bob"}, {"email": "bob@example.com"}):
            await self.request("POST", "signup", json={**self.signup, **change}, status=409)
        await self.request(
            "POST", "login", json={**self.credentials, "password": "wrong-password"}, status=401
        )
        result = await self.login(email="alice@example.com")
        self.assertEqual(result["user"]["id"], self.user["id"])
        self.assertNotIn("hashed_password", result["user"])
        self.assertEqual(result["token_type"], "bearer")
        profile = await self.request("GET", "me", token=result["access_token"])
        self.assertEqual(profile["id"], self.user["id"])
        self.assertNotIn("hashed_password", profile)
        async with self.db() as db:
            password_hash = await db.scalar(select(User.hashed_password))
            stored_hash = await db.scalar(select(RefreshToken.token_hash))
        self.assertNotEqual(password_hash, self.credentials["password"])
        self.assertEqual(stored_hash, hash_refresh_token(result["refresh_token"]))

    async def test_invalid_inputs_and_wrong_token_types(self):
        for path, payload, secret in (
            ("signup", {**self.signup, "password": "pwd-42"}, "pwd-42"),
            ("login", {**self.credentials, "password": "pwd-42"}, "pwd-42"),
            ("refresh", {"refresh_token": ["private-value"]}, "private-value"),
        ):
            response = await self.client.post(path, json=payload)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(secret, response.text)

        tokens = await self.login()
        for token in (None, "malformed", tokens["refresh_token"]):
            await self.request("GET", "sessions", token=token, status=401)
        for token in ("malformed", tokens["access_token"]):
            await self.refresh(token, status=401)

    async def test_expired_token_and_invalid_session_id(self):
        tokens = await self.login()
        claims = decode_token(tokens["access_token"], "access")
        expired = create_access_token(
            claims["sub"], claims["sid"], expires_at=datetime.now(UTC) - timedelta(minutes=1)
        )
        malformed = create_access_token(claims["sub"], "invalid-id")
        for token in (expired, malformed):
            await self.request("GET", "me", token=token, status=401)

    async def test_failed_rotation_rolls_back_and_allows_retry(self):
        original = await self.login()
        async with self.db() as db:
            event.listen(db.sync_session, "loaded_as_persistent", restore_utc)
            with patch.object(db, "commit", side_effect=RuntimeError("commit failed")):
                with self.assertRaisesRegex(RuntimeError, "commit failed"):
                    await auth_service.refresh_tokens(db, original["refresh_token"])
            self.assertFalse(db.in_transaction())
            records = (await db.scalars(select(RefreshToken))).all()
            self.assertEqual(len(records), 1)
            self.assertIsNone(records[0].used_at)
            self.assertIsNone(records[0].replaced_by_id)
        await self.refresh(original["refresh_token"])

    async def test_refresh_rotation_and_replay_revoke_only_one_session(self):
        original = await self.login()
        other = await self.login()
        rotated = await self.refresh(original["refresh_token"])
        self.assertNotEqual(original["access_token"], rotated["access_token"])
        self.assertNotEqual(original["refresh_token"], rotated["refresh_token"])
        async with self.db() as db:
            old = await db.scalar(
                select(RefreshToken).where(
                    RefreshToken.token_hash == hash_refresh_token(original["refresh_token"])
                )
            )
            self.assertIsNotNone(old.used_at)
            self.assertIsNotNone(old.revoked_at)
            replacement = await db.get(RefreshToken, old.replaced_by_id)
            self.assertEqual(replacement.token_hash, hash_refresh_token(rotated["refresh_token"]))
        await self.request("GET", "sessions", token=rotated["access_token"])
        await self.refresh(original["refresh_token"], status=401)
        await self.assert_invalidated(rotated)
        await self.request("GET", "sessions", token=original["access_token"], status=401)
        await self.refresh(other["refresh_token"])

    async def test_refresh_cannot_extend_the_absolute_deadline(self):
        tokens = await self.login()
        deadline = datetime.now(UTC) + timedelta(minutes=1)
        async with self.db.begin() as db:
            await db.execute(update(UserSession).values(absolute_expires_at=deadline))
        rotated = await self.refresh(tokens["refresh_token"])
        for kind in ("access", "refresh"):
            claims = decode_token(rotated[f"{kind}_token"], expected_type=kind)
            self.assertLessEqual(claims["exp"], deadline.timestamp())
        async with self.db() as db:
            session = await db.scalar(select(UserSession))
            self.assertEqual(session.expires_at, session.absolute_expires_at)

    async def test_logout_and_logout_all(self):
        first = await self.login()
        second = await self.login()
        await self.request("POST", "logout", token=first["access_token"])
        await self.assert_invalidated(first)
        third = await self.login()
        await self.request("POST", "logout-all", token=second["access_token"])
        await self.assert_invalidated(second)
        await self.assert_invalidated(third)
        async with self.db() as db:
            for model in (RefreshToken, UserSession):
                unrevoked = select(model.id).where(model.revoked_at.is_(None))
                self.assertIsNone(await db.scalar(unrevoked))

    async def test_sessions_are_scoped_to_owner(self):
        laptop = await self.login(device_name="Laptop")
        phone = await self.login(device_name="Phone")
        bob = {"email": "bob@example.com", "username": "bob"}
        await self.request("POST", "signup", json={**self.signup, **bob}, status=201)
        stranger = await self.login(email=bob["email"])

        sessions = await self.request("GET", "sessions", token=laptop["access_token"])
        self.assertEqual(len(sessions), 2)
        by_name = {item["device_name"]: item for item in sessions}
        self.assertTrue(by_name["Laptop"]["is_current"])
        self.assertFalse(by_name["Phone"]["is_current"])
        target = f"sessions/{by_name['Phone']['session_id']}"
        await self.request("DELETE", target, token=stranger["access_token"], status=404)
        await self.request("GET", "sessions", token=phone["access_token"])
        await self.request("DELETE", target, token=laptop["access_token"])
        await self.assert_invalidated(phone)
        await self.request("POST", "logout-all", token=laptop["access_token"])
        await self.refresh(stranger["refresh_token"])

    async def test_inactive_user_cannot_access_login_or_refresh(self):
        tokens = await self.login()
        async with self.db.begin() as db:
            await db.execute(update(User).values(is_active=False))
        await self.assert_invalidated(tokens)
        await self.request("POST", "login", json=self.credentials, status=403)

    async def test_session_inactivity_and_absolute_expiry(self):
        past = datetime.now(UTC) - timedelta(days=1)
        for field in ("expires_at", "absolute_expires_at"):
            with self.subTest(field=field):
                tokens = await self.login()
                async with self.db.begin() as db:
                    await db.execute(update(UserSession).values({field: past}))
                await self.assert_invalidated(tokens)
