"""Role assignments and permissions."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.authorization import require_permission, require_role
from app.models.user import User
from app.services.auth_service import auth_service
from app.utils.responses import success_response

router = APIRouter(tags=["Roles"])
read_roles = [Depends(require_permission("roles:read"))]
manage_roles = [Depends(require_role("admin")), Depends(require_permission("roles:manage"))]


@router.get("/roles", dependencies=read_roles, summary="List roles and their permissions")
async def role_catalog(request: Request, db: AsyncSession = Depends(get_db)):
    roles = await auth_service.list_roles(db)
    return success_response(request, "Roles retrieved", data=roles)


@router.get(
    "/users/{user_id}/roles",
    dependencies=read_roles,
    summary="Get a user's roles and permissions",
)
async def user_roles(user_id: UUID, request: Request, db: AsyncSession = Depends(get_db)):
    access = await auth_service.get_user_access(db, user_id)
    return success_response(request, "User roles retrieved", data=access)


@router.put(
    "/users/{user_id}/roles/{role}", dependencies=manage_roles, summary="Grant a role"
)
async def grant_role(
    user_id: UUID,
    role: str,
    request: Request,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    access = await auth_service.change_role(db, actor.id, user_id, role, grant=True)
    return success_response(request, "Role granted", data=access)


@router.delete(
    "/users/{user_id}/roles/{role}", dependencies=manage_roles, summary="Revoke a role"
)
async def revoke_role(
    user_id: UUID,
    role: str,
    request: Request,
    actor: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    access = await auth_service.change_role(db, actor.id, user_id, role, grant=False)
    return success_response(request, "Role revoked", data=access)
