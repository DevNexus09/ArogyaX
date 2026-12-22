import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.modules.notes.models import PersonalNote
from app.modules.notes.schemas import NoteFields
from app.modules.profiles.models import PatientProfile
from app.modules.sync import registry
from app.modules.sync.models import ProcessedOp
from app.modules.sync.registry import SyncPolicy, register_syncable
from tests.conftest import MakeUser, auth_header
from tests.sync.helpers import NOTE, PUSH, make_op, pull, push


@pytest.fixture
def notes_policy(request: pytest.FixtureRequest) -> Iterator[None]:
    """Run the test with personal_notes under another policy (no such table exists yet)."""
    original = registry._REGISTRY["personal_notes"]
    register_syncable(
        PersonalNote,
        request.param,
        NoteFields,
        original.visible_to,
        audit_entity="personal_note",
    )
    yield
    registry._REGISTRY["personal_notes"] = original


async def _count(db: AsyncSession, model: Any) -> int:
    return await db.scalar(select(func.count()).select_from(model)) or 0


async def test_requires_login(db_client: AsyncClient) -> None:
    assert (await db_client.post(PUSH, json={"ops": []})).status_code == 401


async def test_create_update_delete(
    db_client: AsyncClient,
    db_session: AsyncSession,
    make_user: MakeUser,
    audits: list[dict[str, Any]],
) -> None:
    user = await make_user()
    create = make_op()
    [created] = await push(db_client, user, create)
    assert created["status"] == "applied" and created["version"] == 1
    assert created["row"]["title"] == NOTE["title"] and created["row"]["id"] == create["row_id"]
    assert audits[-1]["action"] == "personal_note.create"
    assert "since when" not in str(audits[-1]["meta"])  # names of fields, never text

    row_id = create["row_id"]
    [updated] = await push(
        db_client, user, make_op(row_id=row_id, base_version=1, payload={**NOTE, "body": "new"})
    )
    assert updated["status"] == "applied" and updated["version"] == 2
    assert updated["row"]["body"] == "new"
    assert audits[-1]["meta"] == {"fields": ["body"], "via": "sync"}

    [deleted] = await push(
        db_client, user, make_op(row_id=row_id, op="delete", base_version=2, payload=None)
    )
    assert deleted["status"] == "applied" and deleted["version"] == 3
    row = await db_session.get(PersonalNote, uuid.UUID(row_id))
    assert row is not None and row.deleted_at is not None and row.owner_id == user.id


async def test_same_op_twice_is_a_no_op(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    user = await make_user()
    op = make_op()
    [first], [second] = await push(db_client, user, op), await push(db_client, user, op)
    assert (first["status"], second["status"]) == ("applied", "duplicate")
    assert second["version"] == 1 and second["row"] == first["row"]
    assert await _count(db_session, PersonalNote) == 1

    # Also inside one request.
    twin = make_op()
    assert [r["status"] for r in await push(db_client, user, twin, twin)] == [
        "applied",
        "duplicate",
    ]


async def test_duplicate_reports_the_version_it_produced_not_the_current_one(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    """The client rebases its next edit on this; the current version would hide a conflict."""
    user = await make_user()
    op = make_op()
    await push(db_client, user, op)
    await push(db_client, user, make_op(row_id=op["row_id"], base_version=1))
    [again] = await push(db_client, user, op)
    assert again["version"] == 1 and again["row"]["version"] == 2


async def test_processed_ops_hold_no_row_data(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    op = make_op()
    await push(db_client, await make_user(), op)
    done = await db_session.get(ProcessedOp, uuid.UUID(op["op_id"]))
    assert done is not None and done.result == {"version": 1}


async def test_stale_version_is_a_conflict_with_the_server_row(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user()
    op = make_op()
    await push(db_client, user, op)
    await push(
        db_client,
        user,
        make_op(row_id=op["row_id"], base_version=1, payload={**NOTE, "body": "phone"}),
    )
    stale = make_op(row_id=op["row_id"], base_version=1, payload={**NOTE, "body": "laptop"})
    [conflict] = await push(db_client, user, stale)
    assert conflict["status"] == "conflict"
    assert conflict["row"]["body"] == "phone" and conflict["row"]["version"] == 2
    # Not remembered as processed: it is judged again, not answered with "duplicate".
    assert (await push(db_client, user, stale))[0]["status"] == "conflict"

    [stale_delete] = await push(
        db_client, user, make_op(row_id=op["row_id"], op="delete", base_version=1, payload=None)
    )
    assert stale_delete["status"] == "conflict"


async def test_edit_of_a_deleted_row_conflicts_and_keep_mine_restores_it(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user()
    op = make_op()
    row_id = op["row_id"]
    await push(db_client, user, op)
    gone = make_op(row_id=row_id, op="delete", base_version=1, payload=None)
    await push(db_client, user, gone)

    [conflict] = await push(db_client, user, make_op(row_id=row_id, base_version=1))
    assert conflict["status"] == "conflict" and conflict["row"]["deleted_at"]
    [restored] = await push(db_client, user, make_op(row_id=row_id, base_version=2))
    assert restored["status"] == "applied" and restored["row"]["deleted_at"] is None

    # Deleting what another device already deleted is fine, not an error.
    await push(db_client, user, make_op(row_id=row_id, op="delete", base_version=3, payload=None))
    [twice] = await push(
        db_client, user, make_op(row_id=row_id, op="delete", base_version=3, payload=None)
    )
    assert twice["status"] == "duplicate"


@pytest.mark.parametrize("notes_policy", [SyncPolicy.APPEND_ONLY], indirect=True)
async def test_append_only(notes_policy: None, db_client: AsyncClient, make_user: MakeUser) -> None:
    user = await make_user()
    op = make_op()
    row_id = op["row_id"]
    results = await push(
        db_client,
        user,
        op,
        make_op(row_id=row_id, payload={**NOTE, "body": "changed"}),  # same row, new op id
        make_op(row_id=row_id, base_version=1),
        make_op(row_id=row_id, op="delete", base_version=1, payload=None),
    )
    assert [r["status"] for r in results] == ["applied", "duplicate", "rejected", "rejected"]
    assert results[1]["row"]["body"] == NOTE["body"]  # the first text stands
    assert results[2]["reason"] == results[3]["reason"] == "append_only"


@pytest.mark.parametrize(
    "notes_policy",
    [SyncPolicy.CLINICIAN_AUTHORED, SyncPolicy.SERVER_AUTHORITATIVE],
    indirect=True,
)
async def test_clients_cannot_write_server_owned_tables(
    notes_policy: None, db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    [res] = await push(db_client, await make_user(), make_op())
    assert res["status"] == "rejected" and res["reason"] == "read_only"
    assert await _count(db_session, PersonalNote) == 0


async def test_someone_elses_row_and_op_id_are_refused(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    alice, bob = await make_user(), await make_user()
    op = make_op()
    await push(db_client, alice, op)
    results = await push(
        db_client,
        bob,
        make_op(row_id=op["row_id"], base_version=1),
        make_op(row_id=op["row_id"], op="delete", base_version=1, payload=None),
        op,  # replaying Alice's op id
        make_op(op_id=op["op_id"]),
    )
    assert [r["reason"] for r in results] == ["not_allowed"] * 4
    assert all(r["row"] is None for r in results)
    assert (await pull(db_client, bob))["changes"] == []


async def test_one_bad_op_does_not_fail_the_other_199(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    user = await make_user()
    ops = [make_op() for _ in range(200)]
    ops[3] = make_op(table="users")
    ops[50] = make_op(payload={"title": ""})
    ops[51] = make_op(payload={**NOTE, "owner_id": str(uuid.uuid4())})
    ops[52] = make_op(payload={**NOTE, "body": "a\x00b"})  # Postgres text cannot hold NUL
    ops[53] = make_op(row_id=uuid.uuid4())
    ops[54] = make_op(base_version=4)
    ops[199] = make_op(op="delete", base_version=1, payload=None)
    results = await push(db_client, user, *ops)
    reasons = {i: r["reason"] for i, r in enumerate(results) if r["status"] != "applied"}
    assert reasons == {
        3: "unknown_table",
        50: "invalid:title",
        51: "unknown_fields",
        52: "invalid_data",
        53: "row_id_not_uuid7",
        54: "not_found",
        199: "not_found",
    }
    assert await _count(db_session, PersonalNote) == 193


async def test_batch_limit(db_client: AsyncClient, make_user: MakeUser) -> None:
    res = await db_client.post(
        PUSH,
        json={"ops": [make_op() for _ in range(201)]},
        headers=auth_header(await make_user()),
    )
    assert res.status_code == 422


async def test_profile_sync(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    user = await make_user()
    fields = {"full_name": "Rahima", "phone": "01712345678", "height_cm": 160}
    op = make_op(table="patient_profiles", payload=fields)
    [created] = await push(db_client, user, op)
    assert created["status"] == "applied" and created["row"]["phone"] == "+8801712345678"
    row = await db_session.get(PatientProfile, uuid.UUID(op["row_id"]))
    assert row is not None and row.user_id == user.id

    # Another device created its own profile offline, under another id.
    [second] = await push(
        db_client, user, make_op(table="patient_profiles", row_id=uuid7(), payload=fields)
    )
    assert second["status"] == "conflict" and second["row"]["id"] == op["row_id"]

    [deleted] = await push(
        db_client,
        user,
        make_op(
            table="patient_profiles", row_id=op["row_id"], op="delete", base_version=1, payload=None
        ),
    )
    assert deleted["reason"] == "cannot_delete"
    [invalid] = await push(
        db_client,
        user,
        make_op(
            table="patient_profiles", row_id=op["row_id"], base_version=1, payload={"phone": "123"}
        ),
    )
    assert invalid["reason"] == "invalid:phone"
