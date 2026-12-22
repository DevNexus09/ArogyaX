from typing import Annotated

from fastapi import APIRouter, Query

import app.modules.sync.tables  # noqa: F401  (registers the syncable tables)
from app.core.errors import AUTH_ERRORS
from app.models.base import utcnow
from app.modules.auth.deps import CurrentUser, SessionDep
from app.modules.sync import service
from app.modules.sync.schemas import PullOut, PushIn, PushOut, SyncStatusOut

router = APIRouter(prefix="/sync", tags=["sync"], responses=AUTH_ERRORS)

# Postgres bigint; a larger cursor would be a driver error (500) instead of a 422.
Cursor = Annotated[int, Query(ge=0, le=2**63 - 1)]


@router.post("/push")
async def sync_push(body: PushIn, user: CurrentUser, session: SessionDep) -> PushOut:
    results = await service.push(session, user, body.ops)
    await session.commit()
    return PushOut(results=results)


@router.get("/pull")
async def sync_pull(
    user: CurrentUser,
    session: SessionDep,
    cursor: Cursor = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 500,
) -> PullOut:
    return await service.pull(session, user, cursor, limit)


@router.get("/status")
async def sync_status(user: CurrentUser, session: SessionDep) -> SyncStatusOut:
    """Server time (to warn about a wrong device clock) and the newest change of this user."""
    return SyncStatusOut(server_time=utcnow(), latest_seq=await service.latest_seq(session, user))
