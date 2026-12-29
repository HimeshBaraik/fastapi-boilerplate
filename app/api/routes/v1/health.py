"""Application health and infrastructure readiness."""

from fastapi import APIRouter, Depends, Request, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.redis import get_redis
from app.db.session import get_db
from app.dependencies.common import get_app_info
from app.services.health_service import is_ready
from app.utils import messages
from app.utils.responses import success_response

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Check that the API is running")
async def health_check(
    request: Request,
    app_info: dict = Depends(get_app_info),
):
    return success_response(
        request=request,
        message=messages.APP_HEALTHY,
        data={
            "status": "healthy",
            **app_info,
        },
    )


@router.get(
    "/ready",
    summary="Check the database schema and Redis",
    responses={503: {"description": "A dependency is unavailable"}},
)
async def readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """Check the migrated schema and Redis without disclosing connection details."""
    ready = await is_ready(db, redis)
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"ready": ready}
