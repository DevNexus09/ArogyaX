import uuid
from typing import Any

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import client_ip_var
from app.core.security import hash_ip
from app.modules.audit.models import AuditLog
from app.modules.users.models import User

# Keys that would carry raw (possibly health) text. Audit meta keeps ids and field NAMES only.
META_DENYLIST = frozenset(
    {"free_text", "notes", "note", "message", "text", "body", "content", "password", "token"}
)


def _check_meta(value: Any) -> None:
    if isinstance(value, dict):
        bad = META_DENYLIST.intersection(value)
        if bad:
            raise ValueError(f"audit meta must not hold raw text (keys: {sorted(bad)})")
        for item in value.values():
            _check_meta(item)
    elif isinstance(value, list | tuple):
        for item in value:
            _check_meta(item)


async def record_audit(
    session: AsyncSession,
    actor: User | None,
    action: str,
    entity: str,
    entity_id: uuid.UUID,
    meta: dict[str, Any] | None = None,
) -> None:
    """Add an audit row to the caller's transaction: it commits or rolls back with the change.

    actor is None for system/CLI actions. Request id and a keyed IP hash come from the request
    context when there is one.
    """
    meta = meta or {}
    _check_meta(meta)
    session.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            actor_role=actor.role.value if actor else "system",
            action=action,
            entity=entity,
            entity_id=entity_id,
            request_id=structlog.contextvars.get_contextvars().get("request_id"),
            ip_hash=hash_ip(client_ip_var.get()),
            meta=meta,
        )
    )
