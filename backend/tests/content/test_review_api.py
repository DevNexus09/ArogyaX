import uuid
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.content import service
from app.modules.users.models import User, UserRole
from tests.conftest import MakeUser, auth_header
from tests.content.conftest import Approve, current_version, edit_json

QUEUE = "/api/v1/review/queue"
RULE = "RF_TEST_FEVER"


@pytest.fixture(autouse=True)
async def _imported(db_session: AsyncSession, tree: Path) -> None:
    await service.import_content(db_session, tree, "abc123")


async def _post(client: AsyncClient, user: User, version_id: uuid.UUID, **body: str) -> Any:
    url = f"/api/v1/review/versions/{version_id}/decision"
    return await client.post(url, json=body, headers=auth_header(user))


async def test_queue_filters(
    db_client: AsyncClient, make_user: MakeUser, doctor: User, approve: Approve
) -> None:
    await approve(RULE)
    admin = await make_user(UserRole.ADMIN)
    rows = (await db_client.get(QUEUE, headers=auth_header(admin))).json()
    assert len(rows) == 9
    headers = auth_header(doctor)
    rows = (await db_client.get(f"{QUEUE}?type=guidance", headers=headers)).json()
    assert [r["item_key"] for r in rows] == ["fever.bn", "fever.en"]
    rows = (await db_client.get(f"{QUEUE}?status=approved", headers=headers)).json()
    assert [(r["item_type"], r["item_key"]) for r in rows] == [("safety_rule", RULE)]


async def test_only_reviewers_decide(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    version = await current_version(db_session, RULE)
    for role in set(UserRole) - {UserRole.REVIEWER}:
        user = await make_user(role, full_name="X", bmdc_reg_no="A-1")
        res = await _post(db_client, user, version.id, decision="approved", comment="")
        assert res.status_code == 403, role
        expected = 200 if role == UserRole.ADMIN else 403
        assert (await db_client.get(QUEUE, headers=auth_header(user))).status_code == expected
    assert (await db_client.get(QUEUE)).status_code == 401


async def test_decision_needs_reviewer_identity(
    db_client: AsyncClient, db_session: AsyncSession, make_user: MakeUser
) -> None:
    version = await current_version(db_session, RULE)
    unnamed = await make_user(UserRole.REVIEWER)
    res = await _post(db_client, unnamed, version.id, decision="approved", comment="")
    assert res.status_code == 409
    assert "BMDC" in res.json()["error"]["message"]


async def test_decision_is_recorded_and_audited(
    db_client: AsyncClient, db_session: AsyncSession, doctor: User, audits: list[dict[str, Any]]
) -> None:
    version = await current_version(db_session, RULE)
    res = await _post(db_client, doctor, version.id, decision="changes_requested", comment="  ")
    assert res.status_code == 422
    res = await _post(db_client, doctor, version.id, decision="changes_requested", comment="Why 3?")
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["status"] == "changes_requested"
    assert out["latest_decision"]["reviewer_bmdc_no"] == "A-12345"
    assert out["latest_decision"]["comment"] == "Why 3?"
    assert [(a["action"], a["id"], a["actor"].id) for a in audits] == [
        ("review.decision", version.id, doctor.id)
    ]
    assert "Why 3?" not in str(audits[0]["meta"])


async def test_item_shows_previous_approved_version(
    db_client: AsyncClient, db_session: AsyncSession, tree: Path, doctor: User, approve: Approve
) -> None:
    await approve(RULE)
    old = await current_version(db_session, RULE)
    edit_json(tree, "safety/rules.json", lambda d: d[0].update(version=2))
    await service.import_content(db_session, tree, None)
    new = await current_version(db_session, RULE)

    url = f"/api/v1/review/items/{new.item_id}"
    out = (await db_client.get(url, headers=auth_header(doctor))).json()
    assert out["status"] == "in_review" and out["latest_decision"] is None
    assert out["current"]["id"] == str(new.id) and out["current"]["body"]["version"] == 2
    assert out["previous_approved"]["id"] == str(old.id)

    # The old wording can no longer be decided on.
    res = await _post(db_client, doctor, old.id, decision="approved", comment="")
    assert res.status_code == 409


async def test_guidance_item_lists_sources(
    db_client: AsyncClient, db_session: AsyncSession, doctor: User
) -> None:
    version = await current_version(db_session, "fever.en")
    url = f"/api/v1/review/items/{version.item_id}"
    out = (await db_client.get(url, headers=auth_header(doctor))).json()
    assert out["sources"] == [
        {"name": "WHO", "url": "https://www.who.int/", "accessed": "2026-12-01"}
    ]


async def test_unknown_ids_are_404(db_client: AsyncClient, doctor: User) -> None:
    missing = uuid.uuid4()
    res = await db_client.get(f"/api/v1/review/items/{missing}", headers=auth_header(doctor))
    assert res.status_code == 404
    res = await _post(db_client, doctor, missing, decision="approved", comment="")
    assert res.status_code == 404


async def test_admin_sets_reviewer_identity(db_client: AsyncClient, make_user: MakeUser) -> None:
    admin, user = await make_user(UserRole.ADMIN), await make_user(UserRole.REVIEWER)
    url = f"/api/v1/admin/users/{user.id}"
    body = {"full_name": "Dr Real", "bmdc_reg_no": "A-9"}
    out = (await db_client.patch(url, json=body, headers=auth_header(admin))).json()
    assert (out["full_name"], out["bmdc_reg_no"]) == ("Dr Real", "A-9")
    res = await db_client.patch(url, json={"bmdc_reg_no": " "}, headers=auth_header(admin))
    assert res.status_code == 422
