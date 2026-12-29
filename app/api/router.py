
from fastapi import APIRouter

from app.api.routes.v1.router import v1_router
from app.core.config import get_settings


# Main API router.
#
# This router combines all API versions under a common prefix.
api_router = APIRouter()


def register_routers() -> None:
    """
    Register all API version routers.

    Keeping router registration centralized makes it easier
    to manage API versions and feature modules.
    """

    settings = get_settings()

    # Register version 1 endpoints.
    api_router.include_router(
        v1_router,
        prefix=settings.API_V1_PREFIX,
    )

    if settings.ENVIRONMENT == "development":
        from app.api.routes.v1.jobs import router as jobs_router

        api_router.include_router(jobs_router, prefix=settings.API_V1_PREFIX)


# Register routes when this module is imported.
register_routers()
