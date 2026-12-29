"""Development examples for dependencies and error handling."""

from asyncio import timeout

from fastapi import APIRouter, Depends, Request, Response, status
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.db.redis import get_redis
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.common import get_resource
from app.models.user import User
from app.utils import messages
from app.utils.responses import success_response

router = APIRouter(tags=["Development examples"])


@router.get("/exception-test", summary="Trigger a handled application error")
async def exception_test():
    raise AppException(messages.TEST_EXCEPTION_MESSAGE)


@router.get("/test-validation", summary="Validate the age query parameter")
async def test_validation(age: int, request: Request):
    return success_response(
        request=request,
        message=messages.AGE_RECEIVED,
        data={"age": age},
    )


@router.get("/test-yield", summary="Test dependency setup and cleanup")
async def test_yield(
    request: Request,
    resource: str = Depends(get_resource),
):
    return success_response(
        request=request,
        message="Yield dependency tested successfully",
        data={"resource": resource},
    )


@router.get("/test-db", summary="Check database connectivity")
async def test_database_connection(
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("SELECT 1"))

    value = result.scalar_one()

    return {
        "database_connected": True,
        "result": value,
    }


@router.get(
    "/test-redis",
    summary="Ping Redis",
    responses={503: {"description": "Redis is unavailable or the check timed out"}},
)
async def test_redis_connection(
    response: Response,
    redis: Redis = Depends(get_redis),
) -> dict[str, bool]:
    """Send PING and wait up to two seconds for PONG without changing any keys."""
    try:
        async with timeout(2):
            connected = await redis.ping()
    except (RedisError, TimeoutError):
        connected = False

    if not connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"redis_connected": connected}


@router.get("/test-auth", summary="Return the signed-in user's ID and email")
async def test_auth(
    current_user: User = Depends(get_current_user),
):
    return {
        "user_id": str(current_user.id),
        "email": current_user.email,
    }
