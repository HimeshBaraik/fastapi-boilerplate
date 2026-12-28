
from collections.abc import Callable

from fastapi import Depends, HTTPException, status


def require_role(
    required_role: str,
    role_dependency: Callable,
):
    """
    Create a dependency that checks whether
    the authenticated user has the required role.
    """

    def check_role(
        user_role: str = Depends(role_dependency),
    ) -> None:

        if user_role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action",
            )

    return check_role
