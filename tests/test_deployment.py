"""Production settings, public routes and dependency readiness."""

from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app import main
from app.core.config import Settings
from app.db.redis import get_redis
from app.db.session import get_db


def production_settings(**overrides):
    config = {
        "ENVIRONMENT": "production",
        "DEBUG": False,
        "DATABASE_URL": "postgresql://unused.invalid/test",
        "REDIS_URL": "redis://unused.invalid:6379/0",
        "JWT_SECRET_KEY": "only-for-unit-tests-0123456789abcdef",
    }
    return Settings(_env_file=None, **(config | overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        {"DEBUG": True},
        {"JWT_SECRET_KEY": "too-short"},
        {"BACKEND_CORS_ORIGINS": ["*"]},
    ],
)
def test_production_rejects_unsafe_configuration(overrides):
    with pytest.raises(ValidationError):
        production_settings(**overrides)


def test_production_requires_explicit_redis_url(monkeypatch):
    monkeypatch.delenv("REDIS_URL", raising=False)
    with pytest.raises(ValidationError, match="Set REDIS_URL explicitly"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DEBUG=False,
            DATABASE_URL="postgresql://unused.invalid/test",
            JWT_SECRET_KEY="only-for-unit-tests-0123456789abcdef",
        )


async def test_production_only_exposes_application_routes(monkeypatch):
    settings = production_settings()
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    app = main.create_app()
    assert not app.debug
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
        assert response.status_code == 200
        assert "access-control-allow-origin" not in response.headers
        assert (await client.get("/api/v1/auth/me")).status_code == 401
        for path in [
            "/docs",
            "/redoc",
            "/openapi.json",
            "/api/v1/exception-test",
            "/api/v1/test-db",
            "/api/v1/test-redis",
            "/api/v1/test-auth",
            "/api/v1/test-validation",
            "/api/v1/test-yield",
        ]:
            assert (await client.get(path)).status_code == 404
        for path in ["/api/v1/test-email", "/api/v1/test-celery"]:
            assert (await client.post(path)).status_code == 404


async def test_readiness_checks_schema_and_redis(client, monkeypatch):
    redis = AsyncMock()
    redis.ping.return_value = True
    monkeypatch.setitem(main.app.dependency_overrides, get_redis, lambda: redis)
    response = await client.get("ready")
    assert response.status_code == 200
    assert response.json() == {"ready": True}

    redis.ping.side_effect = RedisError("private connection details")
    response = await client.get("ready")
    assert response.status_code == 503
    assert response.json() == {"ready": False}

    redis.ping.side_effect = None
    db = AsyncMock()
    monkeypatch.setitem(main.app.dependency_overrides, get_db, lambda: db)
    db.scalar.return_value = None
    response = await client.get("ready")
    assert response.status_code == 503
    assert response.json() == {"ready": False}

    db.scalar.side_effect = SQLAlchemyError("private connection details")
    response = await client.get("ready")
    assert response.status_code == 503
    assert response.json() == {"ready": False}
    assert (await client.get("health")).status_code == 200
