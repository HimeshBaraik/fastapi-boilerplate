"""Redis connectivity checks without a running Redis server."""

from unittest.mock import AsyncMock

import pytest
from redis.exceptions import ConnectionError

from app.main import app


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
