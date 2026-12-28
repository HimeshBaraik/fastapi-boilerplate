from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AccessDeniedError
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.repo.rbac_repo import get_access


async def get_current_access(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, list[str]]:
    return await get_access(db, user.id)


def require_role(role: str):
    def check(access: dict = Depends(get_current_access)) -> None:
        if role not in access["roles"]:
            raise AccessDeniedError("Required role is missing")

    return check


def require_permission(permission: str):
    def check(access: dict = Depends(get_current_access)) -> None:
        if permission not in access["permissions"]:
            raise AccessDeniedError("Required permission is missing")

    return check
