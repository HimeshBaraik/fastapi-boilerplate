from fastapi import Request
from redis.asyncio import Redis

from app.core.config import get_settings


def create_redis_client() -> Redis:
    """Create one connection pool per application process."""
    return Redis.from_url(
        str(get_settings().REDIS_URL),
        protocol=2,  # Compatible with Redis 5 and newer servers.
        decode_responses=True,
        max_connections=10,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


async def get_redis(request: Request) -> Redis:
    return request.app.state.redis
