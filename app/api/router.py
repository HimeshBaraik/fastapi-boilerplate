from fastapi import APIRouter

from app.api.routes.v1.router import create_v1_router
from app.core.config import Settings


def create_api_router(settings: Settings) -> APIRouter:
    """Mount each API version under its configured prefix."""
    api_router = APIRouter()
    api_router.include_router(
        create_v1_router(development=settings.ENVIRONMENT == "development"),
        prefix=settings.API_V1_PREFIX,
    )
    return api_router
