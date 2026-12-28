from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manages application startup and shutdown.
    """

    # ---------------------------------
    # STARTUP
    # ---------------------------------

    print("Application is starting...")

    yield

    # ---------------------------------
    # SHUTDOWN
    # ---------------------------------

    print("Application is shutting down...")

    await engine.dispose()

    print("Database connection pool closed.")