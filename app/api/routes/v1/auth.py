"""Account creation, sign-in, token refresh and the current profile."""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.authorization import get_current_access
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshTokenRequest, SignupRequest
from app.services.auth_service import auth_service
from app.utils import messages
from app.utils.responses import success_response

router = APIRouter(tags=["Authentication"])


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


@router.post("/signup", status_code=status.HTTP_201_CREATED, summary="Create an account")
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


@router.post("/login", summary="Sign in and start a session")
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


@router.post("/refresh", summary="Exchange a refresh token for a new token pair")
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


@router.get("/me", summary="Get your profile, roles and permissions")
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
