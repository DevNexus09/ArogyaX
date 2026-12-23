import uuid
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import func, select

from app.core.authz import require_roles
from app.core.errors import AUTH_ERRORS, error_responses
from app.modules.audit import service as audit_service
from app.modules.auth.deps import SessionDep
from app.modules.users.models import User, UserRole, UserStatus
from app.modules.users.schemas import UserOut

router = APIRouter(prefix="/admin/users", tags=["admin"], responses=AUTH_ERRORS)
AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


class UserPage(BaseModel):
    items: list[UserOut]
    total: int
    limit: int
    offset: int


class UserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole | None = None
    # pending_verification is reached only by registering, never set by hand.
    status: Literal[UserStatus.ACTIVE, UserStatus.SUSPENDED] | None = None
    full_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
        | None
    ) = None
    bmdc_reg_no: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)] | None
    ) = None

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.model_dump(exclude_none=True):
            raise ValueError("Give at least one field to change")
        return self


@router.get("")
async def list_users(
    _: AdminUser,
    session: SessionDep,
    role: UserRole | None = None,
    user_status: Annotated[UserStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> UserPage:
    where = []
    if role is not None:
        where.append(User.role == role)
    if user_status is not None:
        where.append(User.status == user_status)
    total = await session.scalar(select(func.count()).select_from(User).where(*where))
    rows = await session.scalars(
        select(User)
        .where(*where)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [UserOut.model_validate(u) for u in rows]
    return UserPage(items=items, total=total or 0, limit=limit, offset=offset)


@router.patch("/{user_id}", responses=error_responses(404, 409))
async def update_user(
    user_id: uuid.UUID, body: UserPatch, admin: AdminUser, session: SessionDep
) -> UserOut:
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id:
        # Keeps the last admin from locking everyone out; use the CLI (set-role) instead.
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role or status")

    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for field, value in changes.items():
        setattr(user, field, value)
    await audit_service.record_audit(
        session, admin, "user.update", "user", user.id, meta={"fields": sorted(changes)}
    )
    await session.flush()
    out = UserOut.model_validate(user)
    await session.commit()
    return out
