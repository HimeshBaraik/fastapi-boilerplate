from asyncio import timeout
from uuid import UUID

from asyncpg import PostgresError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException, UserNotFoundError
from app.db.redis import get_redis
from app.db.session import get_db
from app.dependencies.auth import get_current_session_id, get_current_user
from app.dependencies.authorization import get_current_access, require_permission, require_role
from app.dependencies.common import get_app_info, get_resource
from app.models.user import User
from app.repo.rbac_repo import get_access, list_roles
from app.schemas.auth import LoginRequest, RefreshTokenRequest, SignupRequest
from app.services.auth_service import auth_service
from app.utils import messages
from app.utils.responses import success_response

v1_router = APIRouter()
demo_router = APIRouter()


@v1_router.get("/health")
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


@v1_router.get("/ready", responses={503: {"description": "A dependency is unavailable"}})
async def readiness(
    response: Response,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """Check the migrated schema and Redis without disclosing connection details."""
    try:
        async with timeout(5):
            role = await db.scalar(text("SELECT name FROM roles WHERE name = 'user'"))
            ready = role == "user" and await redis.ping()
    except (SQLAlchemyError, PostgresError, RedisError, OSError, TimeoutError):
        ready = False
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"ready": ready}


@demo_router.get("/exception-test")
async def exception_test():
    raise AppException(messages.TEST_EXCEPTION_MESSAGE)


@demo_router.get("/test-validation")
async def test_validation(age: int, request: Request):
    return success_response(
        request=request,
        message=messages.AGE_RECEIVED,
        data={"age": age},
    )


@demo_router.get("/test-yield")
async def test_yield(
    request: Request,
    resource: str = Depends(get_resource),
):
    return success_response(
        request=request,
        message="Yield dependency tested successfully",
        data={"resource": resource},
    )


@demo_router.get("/test-db")
async def test_database_connection(
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("SELECT 1"))

    value = result.scalar_one()

    return {
        "database_connected": True,
        "result": value,
    }


@demo_router.get(
    "/test-redis",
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


@demo_router.get("/test-auth")
async def test_auth(
    current_user: User = Depends(get_current_user),
):
    return {
        "user_id": str(current_user.id),
        "email": current_user.email,
    }


def _user_data(user: User) -> dict:
    return {
        "id": str(user.id),
        "first_name": user.first_name,
        "last_name": user.last_name,
        "username": user.username,
        "email": user.email,
        "is_active": user.is_active,
        "is_verified": user.is_verified,
    }


@v1_router.get("/auth/me")
async def get_profile(
    request: Request,
    current_user: User = Depends(get_current_user),
    access: dict = Depends(get_current_access),
):
    return success_response(
        request=request,
        message=messages.USER_RETRIEVED,
        data={**_user_data(current_user), **access},
    )


@v1_router.get("/auth/roles", dependencies=[Depends(require_permission("roles:read"))])
async def role_catalog(request: Request, db: AsyncSession = Depends(get_db)):
    return success_response(request, "Roles retrieved", data=await list_roles(db))


@v1_router.get(
    "/auth/users/{user_id}/roles", dependencies=[Depends(require_permission("roles:read"))]
)
async def user_roles(user_id: UUID, request: Request, db: AsyncSession = Depends(get_db)):
    if await db.get(User, user_id) is None:
        raise UserNotFoundError("User not found")
    return success_response(request, "User roles retrieved", data=await get_access(db, user_id))


manage_roles = [Depends(require_role("admin")), Depends(require_permission("roles:manage"))]


@v1_router.put("/auth/users/{user_id}/roles/{role}", dependencies=manage_roles)
async def grant_role(
    user_id: UUID,
    role: str,
    request: Request,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    access = await auth_service.change_role(db, actor.id, user_id, role, grant=True)
    return success_response(request, "Role granted", data=access)


@v1_router.delete("/auth/users/{user_id}/roles/{role}", dependencies=manage_roles)
async def revoke_role(
    user_id: UUID,
    role: str,
    request: Request,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    access = await auth_service.change_role(db, actor.id, user_id, role, grant=False)
    return success_response(request, "Role revoked", data=access)


@v1_router.post("/auth/signup", status_code=status.HTTP_201_CREATED)
async def signup(
    payload: SignupRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await auth_service.signup(db=db, payload=payload)
    return success_response(
        request=request,
        message="User registered successfully",
        status_code=status.HTTP_201_CREATED,
        data={
            **_user_data(user),
            "phone_number": user.phone_number,
            "created_at": user.created_at.isoformat(),
        },
    )


@v1_router.post("/auth/login")
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    result = await auth_service.login(
        db=db,
        payload=payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return success_response(
        request=request,
        message="Login successful",
        data={
            "user": _user_data(result["user"]),
            "access_token": result["access_token"],
            "refresh_token": result["refresh_token"],
            "token_type": result["token_type"],
        },
    )


@v1_router.post("/auth/refresh", status_code=status.HTTP_200_OK)
async def refresh_access_token(
    payload: RefreshTokenRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    result = await auth_service.refresh_tokens(
        db=db,
        refresh_token=payload.refresh_token,
    )

    return success_response(
        request=request,
        message="Tokens refreshed successfully",
        data=result,
    )


@v1_router.post("/auth/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: Request,
    current_user: User = Depends(get_current_user),
    session_id: UUID = Depends(get_current_session_id),
    db: AsyncSession = Depends(get_db),
):
    await auth_service.logout(
        db=db,
        user_id=current_user.id,
        session_id=session_id,
    )

    return success_response(
        request=request,
        message="Logged out successfully",
        data=None,
    )


@v1_router.post("/auth/logout-all", status_code=status.HTTP_200_OK)
async def logout_all(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await auth_service.logout_all(
        db=db,
        user_id=current_user.id,
    )

    return success_response(
        request=request,
        message="Logged out from all devices successfully",
        data=None,
    )


@v1_router.get("/auth/sessions", status_code=status.HTTP_200_OK)
async def get_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    session_id: UUID = Depends(get_current_session_id),
    db: AsyncSession = Depends(get_db),
):
    sessions = await auth_service.get_active_sessions(
        db=db,
        user_id=current_user.id,
    )

    data = [
        {
            "session_id": str(session.id),
            "device_name": session.device_name,
            "user_agent": session.user_agent,
            "ip_address": session.ip_address,
            "created_at": session.created_at.isoformat(),
            "last_used_at": session.last_used_at.isoformat(),
            "expires_at": session.expires_at.isoformat(),
            "is_current": session.id == session_id,
        }
        for session in sessions
    ]

    return success_response(
        request=request,
        message="Sessions retrieved successfully",
        data=data,
    )


@v1_router.delete(
    "/auth/sessions/{session_id}",
    status_code=status.HTTP_200_OK,
)
async def revoke_session(
    session_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    revoked = await auth_service.revoke_session(
        db=db,
        user_id=current_user.id,
        session_id=session_id,
    )

    if not revoked:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    return success_response(
        request=request,
        message="Session revoked successfully",
        data=None,
    )
