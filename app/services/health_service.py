"""Readiness checks for required infrastructure."""

from asyncio import timeout

from asyncpg import PostgresError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession


async def is_ready(db: AsyncSession, redis: Redis) -> bool:
    try:
        async with timeout(5):
            role = await db.scalar(text("SELECT name FROM roles WHERE name = 'user'"))
            return role == "user" and await redis.ping()
    except (SQLAlchemyError, PostgresError, RedisError, OSError, TimeoutError):
        return False
