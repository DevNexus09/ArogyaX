import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.modules.audit import service as audit_service
from app.modules.sync.changelog import lock_owner
from app.modules.sync.models import ChangeLog, ProcessedOp
from app.modules.sync.registry import Syncable, SyncPolicy, all_syncables, get_syncable
from app.modules.sync.schemas import Change, OpResult, PullOut, SyncOp
from app.modules.users.models import User

_WRITABLE = {SyncPolicy.PATIENT_EDITABLE, SyncPolicy.APPEND_ONLY}


class _Rejected(Exception):
    def __init__(self, reason: str) -> None:
        self.reason = reason


def _meta(row: Any) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "version": row.version,
        "updated_at": row.updated_at.isoformat(),
        "deleted_at": row.deleted_at.isoformat() if row.deleted_at else None,
    }


def row_out(entry: Syncable, row: Any) -> dict[str, Any]:
    fields = entry.schema.model_validate(row, from_attributes=True).model_dump(mode="json")
    return {**fields, **_meta(row)}


# --- push ---------------------------------------------------------------------------------------


async def push(session: AsyncSession, user: User, ops: list[SyncOp]) -> list[OpResult]:
    """Apply each op in its own savepoint: a bad op is reported and does not affect the others."""
    await lock_owner(session, user.id)
    return [await _process(session, user, op) for op in ops]


async def _process(session: AsyncSession, user: User, op: SyncOp) -> OpResult:
    entry = get_syncable(op.table)
    if entry is None:
        return _rejected(op, "unknown_table")

    done = await session.get(ProcessedOp, op.op_id)
    if done is not None:
        if done.user_id != user.id:
            return _rejected(op, "not_allowed")
        row = await _get_row(session, entry, op.row_id)
        owned = row is not None and row.owner_id == user.id
        return OpResult(
            op_id=op.op_id,
            status="duplicate",
            version=done.result.get("version"),
            row=row_out(entry, row) if owned else None,
        )

    try:
        async with session.begin_nested():
            result = await _apply(session, user, entry, op)
            # Only state changes are remembered: a conflict or rejection is judged afresh.
            if result.status in {"applied", "duplicate"}:
                session.add(
                    ProcessedOp(op_id=op.op_id, user_id=user.id, result={"version": result.version})
                )
                await session.flush()
            return result
    except _Rejected as exc:
        return _rejected(op, exc.reason)
    except (IntegrityError, DataError):
        # e.g. text Postgres cannot store (a NUL character)
        return _rejected(op, "invalid_data")


def _rejected(op: SyncOp, reason: str) -> OpResult:
    return OpResult(op_id=op.op_id, status="rejected", reason=reason)


async def _get_row(session: AsyncSession, entry: Syncable, row_id: uuid.UUID) -> Any:
    return await session.get(entry.model, row_id, populate_existing=True)


def _validated(entry: Syncable, op: SyncOp) -> dict[str, Any]:
    payload = op.payload or {}
    unknown = payload.keys() - entry.schema.model_fields.keys()
    if unknown:
        raise _Rejected("unknown_fields")  # e.g. owner_id: never taken from the client
    try:
        return entry.schema.model_validate(payload).model_dump()
    except ValidationError as exc:
        fields = sorted({str(e["loc"][0]) for e in exc.errors() if e["loc"]})
        raise _Rejected("invalid:" + ",".join(fields)) from exc


async def _apply(session: AsyncSession, user: User, entry: Syncable, op: SyncOp) -> OpResult:
    if entry.policy not in _WRITABLE:
        raise _Rejected("read_only")

    row = await _get_row(session, entry, op.row_id)
    if row is not None and row.owner_id != user.id:
        raise _Rejected("not_allowed")

    if entry.policy == SyncPolicy.APPEND_ONLY:
        if op.op == "delete" or op.base_version != 0:
            raise _Rejected("append_only")
        if row is not None:
            return OpResult(
                op_id=op.op_id, status="duplicate", version=row.version, row=row_out(entry, row)
            )

    if row is None and entry.singleton:
        # Created on two devices under different ids: the second one is a conflict, not a copy.
        model = entry.model
        row = await session.scalar(
            select(model).where(model.owner_id == user.id).execution_options(populate_existing=True)
        )
        if row is not None:
            return _conflict(entry, op, row)

    if op.op == "delete":
        return await _delete(session, user, entry, op, row)
    values = _validated(entry, op)
    if row is None:
        return await _create(session, user, entry, op, values)
    if op.base_version != row.version:
        return _conflict(entry, op, row)

    changed = sorted(k for k, v in values.items() if getattr(row, k) != v)
    for key in changed:
        setattr(row, key, values[key])
    row.deleted_at = None  # "keep mine" after the other device deleted the row
    return await _finish(session, user, entry, op, row, "update", changed)


def _conflict(entry: Syncable, op: SyncOp, row: Any) -> OpResult:
    return OpResult(op_id=op.op_id, status="conflict", row=row_out(entry, row))


async def _create(
    session: AsyncSession, user: User, entry: Syncable, op: SyncOp, values: dict[str, Any]
) -> OpResult:
    if op.base_version != 0:
        raise _Rejected("not_found")
    if op.row_id.version != 7:
        raise _Rejected("row_id_not_uuid7")
    row = entry.model(id=op.row_id, owner_id=user.id, version=0, **entry.new_row(user), **values)
    session.add(row)
    changed = sorted((op.payload or {}).keys())
    return await _finish(session, user, entry, op, row, "create", changed)


async def _delete(
    session: AsyncSession, user: User, entry: Syncable, op: SyncOp, row: Any
) -> OpResult:
    if entry.singleton:
        raise _Rejected("cannot_delete")
    if row is None:
        raise _Rejected("not_found")
    if row.deleted_at is not None:  # already gone, whichever device did it
        return OpResult(
            op_id=op.op_id, status="duplicate", version=row.version, row=row_out(entry, row)
        )
    if op.base_version != row.version:
        return _conflict(entry, op, row)
    row.deleted_at = utcnow()
    return await _finish(session, user, entry, op, row, "delete", [])


async def _finish(
    session: AsyncSession,
    user: User,
    entry: Syncable,
    op: SyncOp,
    row: Any,
    action: str,
    changed: list[str],
) -> OpResult:
    row.version += 1
    await session.flush()  # also writes change_log (changelog.py)
    # The profile keeps the action names of PUT /me/profile.
    prefix = "profile" if entry.audit_entity == "patient_profile" else entry.audit_entity
    await audit_service.record_audit(
        session,
        user,
        f"{prefix}.{action}",
        entry.audit_entity,
        row.id,
        meta={"fields": changed, "via": "sync"},
    )
    return OpResult(op_id=op.op_id, status="applied", version=row.version, row=row_out(entry, row))


# --- pull ---------------------------------------------------------------------------------------


async def pull(session: AsyncSession, user: User, cursor: int, limit: int) -> PullOut:
    """Rows changed after `cursor` that the user may see, each once and in its current state."""
    visible = [
        and_(
            ChangeLog.table_name == entry.name,
            select(entry.model.id)
            .where(entry.model.id == ChangeLog.row_id, entry.visible_to(user))
            .exists(),
        )
        for entry in all_syncables()
    ]
    log = list(
        await session.scalars(
            select(ChangeLog)
            .where(ChangeLog.seq > cursor, or_(*visible))
            .order_by(ChangeLog.seq)
            .limit(limit + 1)
        )
    )
    has_more = len(log) > limit
    log = log[:limit]

    ids: dict[str, set[uuid.UUID]] = {}
    for change in log:
        ids.setdefault(change.table_name, set()).add(change.row_id)
    changes = []
    for table, row_ids in ids.items():
        entry = get_syncable(table)
        assert entry is not None  # the query only returns registered tables
        rows = await session.scalars(
            select(entry.model)
            .where(entry.model.id.in_(row_ids), entry.visible_to(user))
            .execution_options(populate_existing=True)
        )
        changes += [
            Change(table=table, row=_meta(row) if row.deleted_at else row_out(entry, row))
            for row in rows
        ]
    return PullOut(changes=changes, next_cursor=log[-1].seq if log else cursor, has_more=has_more)


async def latest_seq(session: AsyncSession, user: User) -> int:
    stmt = select(func.max(ChangeLog.seq)).where(ChangeLog.owner_id == user.id)
    return (await session.scalar(stmt)) or 0
