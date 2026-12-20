import uuid
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit import service as audit_service
from app.modules.users.models import User, UserRole, UserStatus
from tests.conftest import MakeUser, auth_header

URL = "/api/v1/admin/users"
NON_ADMIN = [r for r in UserRole if r != UserRole.ADMIN]


@pytest.fixture
def audits(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    async def fake(
        session: AsyncSession,
        actor: User | None,
        action: str,
        entity: str,
        entity_id: uuid.UUID,
        meta: dict[str, Any] | None = None,
    ) -> None:
        calls.append(
            {"actor": actor, "action": action, "entity": entity, "id": entity_id, "meta": meta}
        )

    monkeypatch.setattr(audit_service, "record_audit", fake)
    return calls


# --- every role against both endpoints --------------------------------------


@pytest.mark.parametrize("role", list(UserRole))
async def test_only_admin_can_list_users(
    db_client: AsyncClient, make_user: MakeUser, role: UserRole
) -> None:
    user = await make_user(role)
    res = await db_client.get(URL, headers=auth_header(user))
    assert res.status_code == (200 if role == UserRole.ADMIN else 403)


@pytest.mark.parametrize("role", NON_ADMIN)
async def test_non_admin_cannot_patch_users(
    db_client: AsyncClient, make_user: MakeUser, audits: list[dict[str, Any]], role: UserRole
) -> None:
    caller, target = await make_user(role), await make_user()
    res = await db_client.patch(
        f"{URL}/{target.id}", json={"role": "admin"}, headers=auth_header(caller)
    )
    assert res.status_code == 403
    assert audits == []


async def test_admin_endpoints_need_a_token(db_client: AsyncClient) -> None:
    assert (await db_client.get(URL)).status_code == 401
    assert (await db_client.patch(f"{URL}/{uuid.uuid4()}", json={})).status_code == 401


# --- list -------------------------------------------------------------------


async def test_list_filters_and_paginates(db_client: AsyncClient, make_user: MakeUser) -> None:
    admin = await make_user(UserRole.ADMIN)
    for _ in range(3):
        await make_user(UserRole.DOCTOR)
    await make_user(UserRole.DOCTOR, status=UserStatus.SUSPENDED)
    headers = auth_header(admin)

    res = await db_client.get(URL, params={"role": "doctor", "limit": 2}, headers=headers)
    body = res.json()
    assert res.status_code == 200
    assert body["total"] == 4 and len(body["items"]) == 2
    assert {u["role"] for u in body["items"]} == {"doctor"}
    assert "password_hash" not in body["items"][0]

    page2 = (
        await db_client.get(
            URL, params={"role": "doctor", "limit": 2, "offset": 2}, headers=headers
        )
    ).json()
    ids = {u["id"] for u in body["items"]} | {u["id"] for u in page2["items"]}
    assert len(ids) == 4  # no overlap between pages

    res = await db_client.get(
        URL, params={"role": "doctor", "status": "suspended"}, headers=headers
    )
    assert res.json()["total"] == 1


async def test_list_rejects_bad_paging(db_client: AsyncClient, make_user: MakeUser) -> None:
    headers = auth_header(await make_user(UserRole.ADMIN))
    assert (await db_client.get(URL, params={"limit": 0}, headers=headers)).status_code == 422
    assert (await db_client.get(URL, params={"limit": 101}, headers=headers)).status_code == 422
    assert (await db_client.get(URL, params={"role": "boss"}, headers=headers)).status_code == 422


# --- patch ------------------------------------------------------------------


async def test_admin_changes_role_and_status_and_audits(
    db_client: AsyncClient,
    db_session: AsyncSession,
    make_user: MakeUser,
    audits: list[dict[str, Any]],
) -> None:
    admin, target = await make_user(UserRole.ADMIN), await make_user()
    res = await db_client.patch(
        f"{URL}/{target.id}",
        json={"role": "doctor", "status": "suspended"},
        headers=auth_header(admin),
    )
    assert res.status_code == 200
    assert res.json()["role"] == "doctor" and res.json()["status"] == "suspended"

    await db_session.refresh(target)
    assert target.role == UserRole.DOCTOR and target.status == UserStatus.SUSPENDED
    assert audits == [
        {
            "actor": admin,
            "action": "user.update",
            "entity": "user",
            "id": target.id,
            "meta": {"fields": ["role", "status"]},
        }
    ]


async def test_patch_validation(
    db_client: AsyncClient, make_user: MakeUser, audits: list[dict[str, Any]]
) -> None:
    admin, target = await make_user(UserRole.ADMIN), await make_user()
    headers = auth_header(admin)
    for body in ({}, {"role": "boss"}, {"status": "pending_verification"}, {"email": "x@y.z"}):
        res = await db_client.patch(f"{URL}/{target.id}", json=body, headers=headers)
        assert res.status_code == 422, body
    res = await db_client.patch(f"{URL}/{uuid.uuid4()}", json={"role": "doctor"}, headers=headers)
    assert res.status_code == 404
    assert audits == []


async def test_admin_cannot_change_own_role_or_status(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    admin = await make_user(UserRole.ADMIN)
    res = await db_client.patch(
        f"{URL}/{admin.id}", json={"status": "suspended"}, headers=auth_header(admin)
    )
    assert res.status_code == 409
