import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.users.models import User


async def record_audit(
    session: AsyncSession,
    actor: User | None,
    action: str,
    entity: str,
    entity_id: uuid.UUID,
    meta: dict[str, Any] | None = None,
) -> None:
    """Append an audit row in the caller's transaction. Placeholder: Task 1.4 implements it.

    actor is None for system/CLI actions. meta holds only ids and changed field NAMES.
    """
