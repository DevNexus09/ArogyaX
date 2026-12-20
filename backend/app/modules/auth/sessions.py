"""A session is one refresh-token family: one login on one device, kept alive by rotation."""

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.orm import aliased

from app.core.errors import AUTH_ERRORS, error_responses
from app.models.base import utcnow
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.users.models import RefreshToken

router = APIRouter(prefix="/me/sessions", tags=["sessions"], responses=AUTH_ERRORS)


class SessionOut(BaseModel):
    family_id: uuid.UUID
    device_label: str | None
    created_at: datetime  # first login of this family
    last_used_at: datetime  # most recent login or refresh


async def _revoke(session: SessionDep, *where: object) -> int:
    result = await session.execute(
        update(RefreshToken)
        .where(RefreshToken.revoked_at.is_(None), *where)  # type: ignore[arg-type]
        .values(revoked_at=utcnow())
    )
    await session.commit()
    return int(result.rowcount)  # type: ignore[attr-defined]  # CursorResult for UPDATE


@router.get("")
async def list_sessions(user: CurrentUser, session: SessionDep) -> list[SessionOut]:
    # The live token of each family is the one still unrevoked and unexpired; the family's first
    # token gives the login time.
    live = (
        await session.scalars(
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utcnow(),
            )
            .order_by(RefreshToken.created_at.desc())
        )
    ).all()
    if not live:
        return []
    first = aliased(RefreshToken)
    rows = await session.execute(
        select(first.family_id, func.min(first.created_at))
        .where(first.family_id.in_([t.family_id for t in live]))
        .group_by(first.family_id)
    )
    started = {family_id: at for family_id, at in rows}
    return [
        SessionOut(
            family_id=t.family_id,
            device_label=t.device_label,
            created_at=started[t.family_id],
            last_used_at=t.created_at,
        )
        for t in live
    ]


@router.delete(
    "/{family_id}", status_code=status.HTTP_204_NO_CONTENT, responses=error_responses(404)
)
async def revoke_session(family_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    revoked = await _revoke(
        session, RefreshToken.user_id == user.id, RefreshToken.family_id == family_id
    )
    if not revoked:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No active session with that id")


@router.post("/revoke-all", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_all_sessions(user: CurrentUser, session: SessionDep) -> None:
    """Ends every session's refresh token. Access tokens already issued live out their 15 min."""
    await _revoke(session, RefreshToken.user_id == user.id)
