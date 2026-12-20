import uuid
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, status

from app.modules.auth.deps import CurrentUser
from app.modules.users.models import User, UserRole


def _forbidden() -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this resource")


def require_roles(*roles: UserRole) -> Callable[[User], Awaitable[User]]:
    """FastAPI dependency: the active current user if their role is listed, else 403."""

    async def guard(user: CurrentUser) -> User:
        if user.role not in roles:
            raise _forbidden()
        return user

    return guard


def ensure_owner_or_roles(
    resource_owner_id: uuid.UUID | None, user: User, *roles: UserRole
) -> None:
    """403 unless the user owns the resource or has one of the roles. No roles = owner only."""
    if user.id != resource_owner_id and user.role not in roles:
        raise _forbidden()
