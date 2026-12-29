
from fastapi import APIRouter

from app.api.routes.v1.router import demo_router, v1_router
from app.core.config import Settings


def create_api_router(settings: Settings) -> APIRouter:
    """Register the routes for this application's environment."""
    api_router = APIRouter()
    api_router.include_router(v1_router, prefix=settings.API_V1_PREFIX)

    if settings.ENVIRONMENT == "development":
        from app.api.routes.v1.jobs import router as jobs_router

        api_router.include_router(demo_router, prefix=settings.API_V1_PREFIX)
        api_router.include_router(jobs_router, prefix=settings.API_V1_PREFIX)

    return api_router
