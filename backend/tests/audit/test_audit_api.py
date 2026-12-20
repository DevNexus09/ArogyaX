import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import utcnow
from app.modules.audit.models import AuditLog
from app.modules.audit.service import record_audit
from app.modules.consents.models import ConsentKind, ConsentText, ConsentTextStatus
from app.modules.users.models import UserRole
from tests.conftest import MakeUser, auth_header

URL = "/api/v1/admin/audit"


async def _rows(db: AsyncSession, entity_id: uuid.UUID) -> list[AuditLog]:
    stmt = select(AuditLog).where(AuditLog.entity_id == entity_id).order_by(AuditLog.at)
    return list((await db.scalars(stmt)).all())


# --- access -----------------------------------------------------------------


@pytest.mark.parametrize("role", list(UserRole))
async def test_only_admin_reads_audit(
    db_client: AsyncClient, make_user: MakeUser, role: UserRole
) -> None:
    res = await db_client.get(URL, headers=auth_header(await make_user(role)))
    assert res.status_code == (200 if role == UserRole.ADMIN else 403)
    assert (await db_client.get(URL)).status_code == 401


async def test_no_write_endpoints(db_client: AsyncClient, make_user: MakeUser) -> None:
    headers = auth_header(await make_user(UserRole.ADMIN))
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        assert (await db_client.request(method, URL, headers=headers)).status_code == 405


# --- filters and pagination -------------------------------------------------


async def test_filters(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    admin, other = await make_user(UserRole.ADMIN), await make_user()
    target = uuid.uuid4()
    await record_audit(db_session, other, "profile.update", "patient_profile", target)
    await record_audit(db_session, other, "profile.create", "patient_profile", target)
    await record_audit(db_session, other, "consent.grant", "consent", target)
    await record_audit(db_session, admin, "profile%.odd", "patient_profile", target)
    headers = auth_header(admin)

    async def actions(**params: str) -> list[str]:
        res = await db_client.get(URL, params=params, headers=headers)
        assert res.status_code == 200, res.text
        return [i["action"] for i in res.json()["items"]]

    assert await actions(actor=str(other.id)) == [
        "consent.grant",
        "profile.create",
        "profile.update",
    ]  # newest first
    assert sorted(await actions(actor=str(other.id), action="profile.")) == [
        "profile.create",
        "profile.update",
    ]
    assert await actions(actor=str(admin.id), action="profile%") == ["profile%.odd"]
    assert await actions(actor=str(other.id), entity="consent") == ["consent.grant"]

    future = (utcnow() + timedelta(days=1)).isoformat()
    assert await actions(actor=str(other.id), since=future) == []
    assert len(await actions(actor=str(other.id), until=future)) == 3


async def test_cursor_pagination_walks_every_row_once(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    admin, actor = await make_user(UserRole.ADMIN), await make_user()
    # Same timestamp for all rows: the id tie-break must still give a stable order.
    same_at = datetime(2026, 12, 1, tzinfo=UTC)
    for i in range(5):
        db_session.add(
            AuditLog(
                at=same_at,
                actor_id=actor.id,
                actor_role="patient",
                action=f"a.{i}",
                entity="x",
                entity_id=uuid.uuid4(),
                meta={},
            )
        )
    await db_session.flush()

    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        params = {"actor": str(actor.id), "limit": "2"} | ({"cursor": cursor} if cursor else {})
        body = (await db_client.get(URL, params=params, headers=auth_header(admin))).json()
        seen += [i["id"] for i in body["items"]]
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert pages == 3 and len(seen) == len(set(seen)) == 5


async def test_bad_query_params(db_client: AsyncClient, make_user: MakeUser) -> None:
    headers = auth_header(await make_user(UserRole.ADMIN))
    for params in ({"cursor": "!!not-base64"}, {"limit": "0"}, {"limit": "201"}, {"actor": "nope"}):
        assert (await db_client.get(URL, params=params, headers=headers)).status_code == 422, params


# --- write paths from Tasks 1.2 / 1.3 now leave real rows -------------------


async def test_admin_patch_writes_audit_row(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    admin, target = await make_user(UserRole.ADMIN), await make_user()
    res = await db_client.patch(
        f"/api/v1/admin/users/{target.id}",
        json={"role": "doctor"},
        headers=auth_header(admin) | {"X-Request-ID": "req-123"},
    )
    assert res.status_code == 200
    (row,) = await _rows(db_session, target.id)
    assert (row.action, row.actor_id, row.meta) == ("user.update", admin.id, {"fields": ["role"]})
    assert row.request_id == "req-123" and row.ip_hash  # request context reached the service


async def test_profile_writes_audit_rows(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    user = await make_user()
    headers = auth_header(user)
    res = await db_client.put(
        "/api/v1/me/profile", json={"version": 0, "full_name": "Rahima"}, headers=headers
    )
    profile_id = uuid.UUID(res.json()["id"])
    await db_client.put(
        "/api/v1/me/profile", json={"version": 1, "full_name": "Rahima B."}, headers=headers
    )
    rows = await _rows(db_session, profile_id)
    assert [r.action for r in rows] == ["profile.create", "profile.update"]
    assert rows[1].meta == {"fields": ["full_name"]}
    assert all("Rahima" not in str(r.meta) for r in rows)


async def test_consent_writes_audit_row(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    db_session.add(
        ConsentText(
            kind=ConsentKind.ONLINE_AI,
            version=1,
            locale="bn",
            body="x",
            status=ConsentTextStatus.APPROVED,
        )
    )
    user = await make_user()
    res = await db_client.post(
        "/api/v1/me/consents",
        json={"kind": "online_ai", "granted": True, "text_version": 1},
        headers=auth_header(user),
    )
    assert res.status_code == 201
    rows = (
        await db_session.scalars(
            select(AuditLog).where(AuditLog.actor_id == user.id, AuditLog.entity == "consent")
        )
    ).all()
    assert [r.action for r in rows] == ["consent.grant"]
