from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.rbac import Role, RolePermission, UserRole


async def get_access(db: AsyncSession, user_id: UUID) -> dict[str, list[str]]:
    rows = await db.execute(
        select(UserRole.role, RolePermission.permission)
        .outerjoin(RolePermission, RolePermission.role == UserRole.role)
        .where(UserRole.user_id == user_id)
    )
    roles = set()
    permissions = set()
    for role, permission in rows:
        roles.add(role)
        if permission is not None:
            permissions.add(permission)
    return {"roles": sorted(roles), "permissions": sorted(permissions)}


async def list_roles(db: AsyncSession) -> dict[str, list[str]]:
    rows = await db.execute(
        select(Role.name, RolePermission.permission)
        .outerjoin(RolePermission, RolePermission.role == Role.name)
        .order_by(Role.name, RolePermission.permission)
    )
    catalog = {}
    for role, permission in rows:
        catalog.setdefault(role, [])
        if permission is not None:
            catalog[role].append(permission)
    return catalog
