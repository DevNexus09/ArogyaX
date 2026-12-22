import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from httpx import AsyncClient
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.ids import uuid7
from app.models.base import utcnow
from app.modules.notes.models import PersonalNote
from app.modules.profiles.models import PatientProfile
from app.modules.sync import service
from app.modules.sync.changelog import lock_owner
from app.modules.sync.models import ChangeLog
from app.modules.sync.schemas import SyncOp
from app.modules.users.models import User, UserStatus
from tests.conftest import BACKEND_DIR, MakeUser, auth_header
from tests.sync.helpers import NOTE, PULL, make_op, pull, push


async def test_requires_login(db_client: AsyncClient) -> None:
    assert (await db_client.get(PULL)).status_code == 401
    assert (await db_client.get("/api/v1/sync/status")).status_code == 401


async def test_pages_walk_every_change_once(db_client: AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    ops = [make_op() for _ in range(5)]
    await push(db_client, user, *ops)
    seen, cursor, pages = [], 0, 0
    while True:
        page = await pull(db_client, user, cursor, limit=2)
        seen += [c["row"]["id"] for c in page["changes"]]
        cursor, pages = page["next_cursor"], pages + 1
        if not page["has_more"]:
            break
    assert sorted(seen) == sorted(o["row_id"] for o in ops) and pages == 3
    assert await pull(db_client, user, cursor) == {
        "changes": [],
        "next_cursor": cursor,
        "has_more": False,
    }


async def test_row_changed_twice_comes_once_in_its_latest_state(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user()
    op = make_op()
    edit = make_op(row_id=op["row_id"], base_version=1, payload={**NOTE, "body": "v2"})
    await push(db_client, user, op, edit)
    [change] = (await pull(db_client, user))["changes"]
    assert change["table"] == "personal_notes"
    assert change["row"]["body"] == "v2" and change["row"]["version"] == 2


async def test_users_only_pull_their_own_rows(db_client: AsyncClient, make_user: MakeUser) -> None:
    alice, bob = await make_user(), await make_user()
    await push(db_client, alice, make_op())
    mine = make_op()
    await push(db_client, bob, mine)
    assert [c["row"]["id"] for c in (await pull(db_client, bob))["changes"]] == [mine["row_id"]]


async def test_tombstone_has_no_content(db_client: AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    op = make_op()
    gone = make_op(row_id=op["row_id"], op="delete", base_version=1, payload=None)
    await push(db_client, user, op, gone)
    [change] = (await pull(db_client, user))["changes"]
    assert change["row"].keys() == {"id", "version", "updated_at", "deleted_at"}
    assert change["row"]["deleted_at"]


async def test_changes_made_through_other_endpoints_are_pulled_too(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user()
    res = await db_client.put(
        "/api/v1/me/profile", json={"version": 0, "full_name": "Karim"}, headers=auth_header(user)
    )
    [change] = (await pull(db_client, user))["changes"]
    assert change["table"] == "patient_profiles"
    assert change["row"]["full_name"] == "Karim" and change["row"]["id"] == res.json()["id"]


async def test_hook_logs_only_real_changes(db_session: AsyncSession, make_user: MakeUser) -> None:
    user = await make_user()  # users are not syncable
    note = PersonalNote(owner_id=user.id, title="t")
    db_session.add(note)
    await db_session.flush()
    note.title = "t"  # same value
    await db_session.flush()
    note.deleted_at = utcnow()
    await db_session.flush()
    log = await db_session.scalars(select(ChangeLog).where(ChangeLog.owner_id == user.id))
    assert [c.op.value for c in log] == ["upsert", "delete"]


async def test_status(db_client: AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    url = "/api/v1/sync/status"
    assert (await db_client.get(url, headers=auth_header(user))).json()["latest_seq"] == 0
    await push(db_client, user, make_op())
    body = (await db_client.get(url, headers=auth_header(user))).json()
    assert body["latest_seq"] == (await pull(db_client, user))["next_cursor"] > 0
    assert body["server_time"].endswith(("Z", "+00:00"))


@pytest.mark.parametrize("query", ["cursor=-1", "limit=0", "limit=501", f"cursor={2**63}"])
async def test_bad_paging_is_422(db_client: AsyncClient, make_user: MakeUser, query: str) -> None:
    res = await db_client.get(f"{PULL}?{query}", headers=auth_header(await make_user()))
    assert res.status_code == 422


# --- committed data: concurrency and migration ----------------------------------------------------


@pytest.fixture
async def committed_user(db_engine: AsyncEngine) -> AsyncIterator[User]:
    """A really committed user, for tests that need two transactions. Removed afterwards."""
    user = User(
        email=f"sync-{uuid.uuid4().hex}@example.com", password_hash="x", status=UserStatus.ACTIVE
    )
    async with AsyncSession(db_engine, expire_on_commit=False) as session:
        session.add(user)
        await session.commit()
    yield user
    async with AsyncSession(db_engine) as session:
        await session.execute(delete(ChangeLog).where(ChangeLog.owner_id == user.id))
        await session.execute(delete(User).where(User.id == user.id))  # cascades
        await session.commit()


@pytest.fixture(autouse=True)
def _no_audit_rows(audits: list[dict[str, Any]]) -> None:
    """audit_log rows cannot be deleted again, so the committed tests must not write any."""


async def test_concurrent_writers_of_one_owner_take_turns(
    db_engine: AsyncEngine, committed_user: User
) -> None:
    """Otherwise seq 6 could be committed and pulled before seq 5, and 5 would never be seen."""
    async with AsyncSession(db_engine) as first, AsyncSession(db_engine) as second:
        await lock_owner(first, committed_user.id)
        waiting = asyncio.create_task(
            service.push(second, committed_user, [SyncOp.model_validate(make_op())])
        )
        await asyncio.sleep(0.3)
        assert not waiting.done()
        await first.commit()
        [result] = await asyncio.wait_for(waiting, 5)
        assert result.status == "applied"
        await second.rollback()


async def test_same_op_from_two_connections_at_once(
    db_engine: AsyncEngine, committed_user: User
) -> None:
    op = SyncOp.model_validate(make_op())

    async def send() -> str:
        async with AsyncSession(db_engine) as session:
            [result] = await service.push(session, committed_user, [op])
            await session.commit()
            return result.status

    assert sorted(await asyncio.gather(send(), send())) == ["applied", "duplicate"]


async def test_migration_makes_existing_profiles_pullable(
    database_url: str, db_engine: AsyncEngine, committed_user: User
) -> None:
    profile_id = uuid7()
    async with AsyncSession(db_engine) as session:
        session.add(
            PatientProfile(id=profile_id, user_id=committed_user.id, owner_id=committed_user.id)
        )
        await session.commit()

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = database_url
    await asyncio.to_thread(command.downgrade, cfg, "0004")
    try:
        async with db_engine.connect() as conn:
            assert await conn.scalar(text("SELECT to_regclass('change_log')")) is None
    finally:
        await asyncio.to_thread(command.upgrade, cfg, "head")
    async with AsyncSession(db_engine) as session:
        page = await service.pull(session, committed_user, 0, 500)
    assert [c.row["id"] for c in page.changes] == [str(profile_id)]
