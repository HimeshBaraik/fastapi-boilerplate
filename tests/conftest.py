"""Shared pytest fixtures for API and database tests."""

import os
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.schema import CreateSchema, DropSchema

# The app caches settings on import. Never connect its default engine to a real DB.
with pytest.MonkeyPatch.context() as env:
    env.setenv("DATABASE_URL", "postgresql+asyncpg://unused.invalid/test")
    env.setenv("REDIS_URL", "redis://unused.invalid:6379/0")
    env.setenv("ENVIRONMENT", "development")
    env.setenv("CELERY_BROKER_URL", "redis://unused.invalid:6379/1")
    env.setenv("CELERY_RESULT_BACKEND", "redis://unused.invalid:6379/2")
    env.setenv("EMAIL_BACKEND", "preview")
    env.setenv("EMAIL_FROM", "no-reply@example.com")
    env.setenv("TEST_EMAIL_TO", "developer@example.com")
    env.setenv("JWT_SECRET_KEY", "auth-tests-only-0123456789abcdef0123456789abcdef")
    env.setenv("JWT_ALGORITHM", "HS256")
    env.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    env.setenv("REFRESH_TOKEN_EXPIRE_DAYS", "7")
    env.setenv("SESSION_ABSOLUTE_EXPIRE_DAYS", "90")
    env.setenv("API_V1_PREFIX", "/api/v1")
    env.setattr("app.core.logging.setup_logging", lambda: None)
    from app.db.session import get_db
    from app.main import app


@pytest.fixture
async def engine():
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        if not url.startswith("postgresql+asyncpg://"):
            pytest.fail("TEST_DATABASE_URL must use postgresql+asyncpg://")
        schema = f"test_{uuid4().hex}"
        engine = create_async_engine(
            url, connect_args={"server_settings": {"search_path": schema}}
        )
    else:
        engine = create_async_engine("sqlite+aiosqlite://")

        @event.listens_for(engine.sync_engine, "connect")
        def register_now(connection, _):
            connection.create_function("now", 0, lambda: datetime.now(UTC).isoformat())
            connection.execute("PRAGMA foreign_keys=ON")

    try:
        if url:
            async with engine.begin() as connection:
                await connection.execute(CreateSchema(schema))
        try:
            yield engine
        finally:
            if url:
                async with engine.begin() as connection:
                    await connection.execute(DropSchema(schema, cascade=True))
    finally:
        await engine.dispose()


@pytest.fixture
async def migrate(engine):
    async def run(operation=command.upgrade, revision="head"):
        def apply(connection):
            config = Config("alembic.ini", attributes={"connection": connection})
            operation(config, revision)

        async with engine.begin() as connection:
            await connection.run_sync(apply)

    await run()
    return run


def restore_utc(session, instance):
    # SQLite drops timezone information on read. PostgreSQL retains it.
    for name, value in vars(instance).items():
        if isinstance(value, datetime) and value.tzinfo is None:
            set_committed_value(instance, name, value.replace(tzinfo=UTC))


@pytest.fixture
def session_factory(engine, migrate):
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    def new_session():
        session = sessions()
        if engine.dialect.name == "sqlite":
            event.listen(session.sync_session, "loaded_as_persistent", restore_utc)
        return session

    return new_session


@pytest.fixture
async def db(session_factory):
    async with session_factory() as session:
        yield session


@pytest.fixture
async def client(session_factory, monkeypatch):
    async def test_db():
        async with session_factory() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test/api/v1/"
    ) as client:
        yield client
