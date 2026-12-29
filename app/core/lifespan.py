from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db.redis import create_redis_client
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manages application startup and shutdown.
    """

    print("Application is starting...")
    try:
        async with create_redis_client() as redis:
            app.state.redis = redis
            yield
    finally:
        print("Application is shutting down...")
        await engine.dispose()
        print("Database connection pool closed.")
