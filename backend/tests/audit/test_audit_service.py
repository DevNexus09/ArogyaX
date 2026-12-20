import uuid

import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import client_ip_var
from app.modules.audit.models import AuditLog
from app.modules.audit.service import META_DENYLIST, record_audit
from app.modules.users.models import UserRole
from tests.conftest import MakeUser


async def test_record_audit_writes_row_in_callers_transaction(
    db_session: AsyncSession, make_user: MakeUser
) -> None:
    actor = await make_user(UserRole.ADMIN)
    entity_id = uuid.uuid4()
    token = client_ip_var.set("203.0.113.7")
    try:
        await record_audit(
            db_session, actor, "user.update", "user", entity_id, meta={"fields": ["role"]}
        )
    finally:
        client_ip_var.reset(token)

    row = (await db_session.scalars(select(AuditLog).where(AuditLog.entity_id == entity_id))).one()
    assert row.actor_id == actor.id and row.actor_role == "admin"
    assert (row.action, row.entity, row.meta) == ("user.update", "user", {"fields": ["role"]})
    assert row.ip_hash and len(row.ip_hash) == 64 and "203.0.113.7" not in row.ip_hash
    assert row.at.tzinfo is not None


async def test_system_actor(db_session: AsyncSession) -> None:
    entity_id = uuid.uuid4()
    await record_audit(db_session, None, "user.create_admin", "user", entity_id)
    row = (await db_session.scalars(select(AuditLog).where(AuditLog.entity_id == entity_id))).one()
    assert row.actor_id is None and row.actor_role == "system" and row.meta == {}
    assert row.ip_hash is None


@pytest.mark.parametrize("key", sorted(META_DENYLIST))
async def test_meta_denylist_rejects_raw_text_keys(db_session: AsyncSession, key: str) -> None:
    with pytest.raises(ValueError, match="raw text"):
        await record_audit(db_session, None, "x.y", "x", uuid.uuid4(), meta={key: "chest pain"})
    with pytest.raises(ValueError, match="raw text"):  # nested too
        await record_audit(
            db_session, None, "x.y", "x", uuid.uuid4(), meta={"changes": [{key: "x"}]}
        )


def test_denylist_covers_the_required_keys() -> None:
    assert {"free_text", "notes", "message"} <= META_DENYLIST


async def test_audit_log_is_append_only(db_session: AsyncSession) -> None:
    entity_id = uuid.uuid4()
    await record_audit(db_session, None, "x.create", "x", entity_id)
    await db_session.flush()
    where = AuditLog.entity_id == entity_id

    for stmt in (
        update(AuditLog).where(where).values(action="x.tampered"),
        delete(AuditLog).where(where),
        text("TRUNCATE audit_log"),
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            async with db_session.begin_nested():  # roll back just this statement
                await db_session.execute(stmt)

    db_session.expire_all()
    row = (await db_session.scalars(select(AuditLog).where(where))).one()
    assert row.action == "x.create"
