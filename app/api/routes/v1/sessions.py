"""Session management for the signed-in user."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_session_id, get_current_user
from app.models.user import User
from app.services.auth_service import auth_service
from app.utils.responses import success_response

router = APIRouter(tags=["Sessions"])


@router.post("/logout", summary="End the current session")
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


@router.post("/logout-all", summary="Sign out on all devices")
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


@router.get("/sessions", summary="List your active sessions")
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


@router.delete("/sessions/{session_id}", summary="Revoke one of your sessions")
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
