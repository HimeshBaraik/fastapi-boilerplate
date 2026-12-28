from fastapi import APIRouter, Request, Depends, status

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException
from app.dependencies.auth import get_current_user_id, get_current_user
from app.models.user import User
from app.utils.responses import success_response
from app.utils import messages
from app.dependencies.common import get_app_info, get_resource
from app.db.session import get_db

from app.core.security import create_access_token

from app.dependencies.auth import get_current_user_id_from_refresh_token

from app.schemas.auth import SignupRequest, LoginRequest, RefreshTokenRequest

from app.services.auth_service import AuthService

from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models.user import User
from app.dependencies.auth import (
    get_current_user,
    get_current_session_id,
)
from app.services.auth_service import auth_service
from app.utils.responses import success_response


auth_service = AuthService()


v1_router = APIRouter()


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


@v1_router.get("/exception-test")
async def exception_test():
    raise AppException(messages.TEST_EXCEPTION_MESSAGE)


@v1_router.get("/test-validation")
async def test_validation(age: int, request: Request):
    return success_response(
        request=request,
        message=messages.AGE_RECEIVED,
        data={"age": age},
    )

@v1_router.get("/test-yield")
async def test_yield(
    request: Request,
    resource: str = Depends(get_resource),
):
    return success_response(
        request=request,
        message="Yield dependency tested successfully",
        data={"resource": resource},
    )

@v1_router.get("/test-db")
async def test_database_connection(
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(text("SELECT 1"))

    value = result.scalar_one()

    return {
        "database_connected": True,
        "result": value,
    }

@v1_router.get("/test-auth")
async def test_auth(
    current_user: User = Depends(get_current_user),
):
    return {
        "user_id": str(current_user.id),
        "email": current_user.email,
    }


@v1_router.post(
    "/auth/signup",
    status_code=status.HTTP_201_CREATED,
)
async def signup(
    payload: SignupRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await auth_service.signup(
        db=db,
        payload=payload,
    )

    return success_response(
        request=request,
        message="User registered successfully",
        data={
            "id": str(user.id),
            "first_name": user.first_name,
            "last_name": user.last_name,
            "username": user.username,
            "email": user.email,
            "phone_number": user.phone_number,
            "is_active": user.is_active,
            "is_verified": user.is_verified,
            "created_at": user.created_at.isoformat(),
        },
    )


@v1_router.post(
    "/auth/login",
    status_code=status.HTTP_200_OK,
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    # Extract client information
    user_agent = request.headers.get("user-agent")

    ip_address = (
        request.client.host
        if request.client
        else None
    )

    # Call authentication service
    result = await auth_service.login(
        db=db,
        payload=payload,
        user_agent=user_agent,
        ip_address=ip_address,
    )

    user = result["user"]

    return success_response(
        request=request,
        message="Login successful",
        data={
            "user": {
                "id": str(user.id),
                "first_name": user.first_name,
                "last_name": user.last_name,
                "username": user.username,
                "email": user.email,
                "is_active": user.is_active,
                "is_verified": user.is_verified,
            },
            "access_token": result["access_token"],
            "refresh_token": result["refresh_token"],
            "token_type": "bearer",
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
            "created_at": session.created_at,
            "last_used_at": session.last_used_at,
            "expires_at": session.expires_at,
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