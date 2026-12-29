
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import create_api_router

from app.core.config import get_settings
from app.core.lifespan import lifespan
from app.core.logging import setup_logging

from app.middleware.request_id import RequestIDMiddleware
from app.middleware.logging import LoggingMiddleware

from app.core.exception_handlers import (
    app_exception_handler,
    validation_exception_handler,
)
from app.core.exceptions import AppException


def create_app() -> FastAPI:
    """
    Application factory.

    Creates and configures the FastAPI application.
    """

    settings = get_settings()

    # Configure logging before the application starts.
    setup_logging()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        openapi_url="/openapi.json" if settings.ENVIRONMENT == "development" else None,
        lifespan=lifespan,
    )

    # Register exception handlers.
    app.add_exception_handler(
        AppException,
        app_exception_handler
    )
    app.add_exception_handler(
        RequestValidationError,
        validation_exception_handler
    )

    # Register custom middlewares.
    app.add_middleware(LoggingMiddleware)
    app.add_middleware(RequestIDMiddleware)

    # Register CORS middleware.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.BACKEND_CORS_ORIGINS,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=settings.CORS_ALLOW_METHODS,
        allow_headers=settings.CORS_ALLOW_HEADERS,
        expose_headers=settings.CORS_EXPOSE_HEADERS,
        max_age=settings.CORS_MAX_AGE,
    )

    # Register application routes.
    app.include_router(create_api_router(settings))

    return app


# Expose ASGI application instance for Uvicorn.
app = create_app()
