"""Writes change_log rows for every registered model, in the same transaction as the change.

An after_flush hook rather than an explicit call in each service: a forgotten call would mean a
change that never reaches the user's other devices, and nothing would fail. With the hook, the
Phase 1 profile endpoint and every later module are covered without knowing about sync.
Limits: bulk `update()`/`delete()` statements skip the ORM and so skip this hook, and a hard delete
cannot be synced (there is no row left to send) — soft-delete syncable rows instead.
"""

import uuid
from typing import Any

from sqlalchemy import event, insert, inspect, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.models.base import SyncMixin
from app.modules.sync.models import ChangeLog, ChangeOp
from app.modules.sync.registry import get_syncable

# seq numbers are handed out before commit, so two writers could commit 6 before 5 and a pull in
# between would step over 5 for good. Writers of one owner's rows therefore take turns.
_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")


def _lock_key(owner_id: uuid.UUID) -> dict[str, str]:
    return {"key": f"sync:{owner_id}"}


async def lock_owner(session: AsyncSession, owner_id: uuid.UUID) -> None:
    """Take the owner's sync lock until commit. Call before locking any of their rows, so that
    every writer takes the two locks in the same order (no deadlocks)."""
    await session.execute(_LOCK, _lock_key(owner_id))


@event.listens_for(Session, "after_flush")
def _log_changes(session: Session, _context: Any) -> None:
    changes = []
    for obj in {*session.new, *session.dirty}:
        if not isinstance(obj, SyncMixin):
            continue
        table = inspect(obj).mapper.local_table.name
        if get_syncable(table) is None:
            continue
        if obj not in session.new and not session.is_modified(obj):
            continue
        changes.append(
            {
                "table_name": table,
                "row_id": obj.id,  # type: ignore[attr-defined]  # every syncable has UUIDPk
                "owner_id": obj.owner_id,
                "op": ChangeOp.DELETE if obj.deleted_at else ChangeOp.UPSERT,
            }
        )
    if not changes:
        return
    connection = session.connection()
    for owner_id in sorted({c["owner_id"] for c in changes}):
        connection.execute(_LOCK, _lock_key(owner_id))
    connection.execute(insert(ChangeLog), changes)
