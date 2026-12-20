import base64
import binascii
import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime, BaseModel, ConfigDict
from sqlalchemy import select, tuple_

from app.core.authz import require_roles
from app.core.errors import AUTH_ERRORS
from app.modules.audit.models import AuditLog
from app.modules.auth.deps import SessionDep
from app.modules.users.models import User, UserRole

# Read-only by design: there are no write endpoints for the audit log.
router = APIRouter(prefix="/admin/audit", tags=["admin"], responses=AUTH_ERRORS)
AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    at: datetime
    actor_id: uuid.UUID | None
    actor_role: str
    action: str
    entity: str
    entity_id: uuid.UUID
    request_id: str | None
    meta: dict[str, Any]


class AuditPage(BaseModel):
    items: list[AuditOut]
    next_cursor: str | None


def _encode_cursor(row: AuditLog) -> str:
    raw = f"{row.at.isoformat()}|{row.id}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def _decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        at, row_id = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(at), uuid.UUID(row_id)
    except (binascii.Error, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid cursor") from exc


@router.get("")
async def list_audit(
    _: AdminUser,
    session: SessionDep,
    actor: uuid.UUID | None = None,
    entity: Annotated[str | None, Query(max_length=64)] = None,
    entity_id: uuid.UUID | None = None,
    action: Annotated[str | None, Query(max_length=64, description="Action prefix")] = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AuditPage:
    stmt = select(AuditLog)
    if actor is not None:
        stmt = stmt.where(AuditLog.actor_id == actor)
    if entity is not None:
        stmt = stmt.where(AuditLog.entity == entity)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action, autoescape=True))
    if since is not None:
        stmt = stmt.where(AuditLog.at >= since)
    if until is not None:
        stmt = stmt.where(AuditLog.at < until)
    if cursor:
        stmt = stmt.where(tuple_(AuditLog.at, AuditLog.id) < tuple_(*_decode_cursor(cursor)))

    # Newest first; id breaks ties between rows with the same timestamp. One extra row tells us
    # whether there is a next page.
    rows = list(
        await session.scalars(
            stmt.order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(limit + 1)
        )
    )
    more = len(rows) > limit
    rows = rows[:limit]
    return AuditPage(
        items=[AuditOut.model_validate(r) for r in rows],
        next_cursor=_encode_cursor(rows[-1]) if more else None,
    )
