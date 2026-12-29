"""Redis connectivity checks without a running Redis server."""

from unittest.mock import AsyncMock

import pytest
from redis.exceptions import ConnectionError

from app.core.config import Settings
from app.main import app


@pytest.mark.parametrize(
    "url,base,query",
    [
        ("redis://red-example:6379", "redis://red-example:6379", ""),
        (
            "rediss://default:p%40ss@redis.example.com:6380/0?db=0&ssl_cert_reqs=required",
            "rediss://default:p%40ss@redis.example.com:6380",
            "?ssl_cert_reqs=required",
        ),
    ],
)
def test_celery_uses_configured_redis_server(monkeypatch, url, base, query):
    monkeypatch.delenv("CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("CELERY_RESULT_BACKEND", raising=False)
    settings = Settings(
        _env_file=None, DATABASE_URL="unused", JWT_SECRET_KEY="test", REDIS_URL=url
    )
    assert str(settings.CELERY_BROKER_URL) == f"{base}/1{query}"
    assert str(settings.CELERY_RESULT_BACKEND) == f"{base}/2{query}"


def test_explicit_celery_servers_take_precedence():
    settings = Settings(
        _env_file=None,
        DATABASE_URL="unused",
        JWT_SECRET_KEY="test",
        REDIS_URL="redis://cache:6379/0",
        CELERY_BROKER_URL="redis://broker:6379/0",
        CELERY_RESULT_BACKEND="redis://results:6379/0",
    )
    assert str(settings.CELERY_BROKER_URL) == "redis://broker:6379/0"
    assert str(settings.CELERY_RESULT_BACKEND) == "redis://results:6379/0"


async def test_redis_connected(client, monkeypatch):
    async with app.router.lifespan_context(app):
        ping = AsyncMock(return_value=True)
        monkeypatch.setattr(app.state.redis, "ping", ping)
        response = await client.get("test-redis")

    ping.assert_awaited_once_with()
    assert response.status_code == 200
    assert response.json() == {"redis_connected": True}


@pytest.mark.parametrize("error", [ConnectionError("private details"), TimeoutError()])
async def test_redis_unavailable(client, monkeypatch, error):
    async with app.router.lifespan_context(app):
        monkeypatch.setattr(app.state.redis, "ping", AsyncMock(side_effect=error))
        response = await client.get("test-redis")
        health = await client.get("health")

    assert response.status_code == 503
    assert response.json() == {"redis_connected": False}
    assert health.status_code == 200
