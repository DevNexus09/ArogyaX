import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.modules.profiles.models import PatientProfile
from tests.conftest import MakeUser, auth_header

URL = "/api/v1/me/profile"
FULL = {
    "full_name": "Rahima Begum",
    "date_of_birth": "1990-06-15",
    "sex": "female",
    "height_cm": 160,
    "weight_kg": 80,
    "district": "Dhaka",
    "phone": "01712345678",
    "emergency_contact_name": "Karim",
    "emergency_contact_phone": "+8801912345678",
    "known_conditions": ["  high blood pressure ", ""],
    "allergies": ["penicillin"],
    "preferred_reply_script": "banglish",
}


async def test_profile_requires_token(db_client: AsyncClient) -> None:
    assert (await db_client.get(URL)).status_code == 401
    assert (await db_client.put(URL, json={"version": 0})).status_code == 401


async def test_get_before_create_is_404(db_client: AsyncClient, make_user: MakeUser) -> None:
    res = await db_client.get(URL, headers=auth_header(await make_user()))
    assert res.status_code == 404


async def test_create_then_read(
    db_client: AsyncClient,
    db_session: AsyncSession,
    make_user: MakeUser,
    audits: list[dict[str, Any]],
) -> None:
    user = await make_user()
    client_id = uuid7()  # offline-created row keeps its client id
    res = await db_client.put(
        URL, json={**FULL, "id": str(client_id), "version": 0}, headers=auth_header(user)
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["id"] == str(client_id) and body["version"] == 1
    assert body["phone"] == "+8801712345678"  # normalised to E.164
    assert body["known_conditions"] == ["high blood pressure"]
    assert body["bmi"] == 31.3 and isinstance(body["age_years"], int)

    row = await db_session.get(PatientProfile, client_id)
    assert row is not None and row.user_id == user.id and row.owner_id == user.id

    assert (await db_client.get(URL, headers=auth_header(user))).json() == body
    assert audits[-1]["action"] == "profile.create"
    assert audits[-1]["actor"] is user and audits[-1]["id"] == client_id
    assert "full_name" in audits[-1]["meta"]["fields"]
    assert "Rahima" not in str(audits[-1]["meta"])  # field names only, never values


async def test_update_increments_version_and_audits_changed_fields(
    db_client: AsyncClient, make_user: MakeUser, audits: list[dict[str, Any]]
) -> None:
    headers = auth_header(await make_user())
    await db_client.put(URL, json={**FULL, "version": 0}, headers=headers)
    res = await db_client.put(
        URL, json={**FULL, "weight_kg": 70, "allergies": [], "version": 1}, headers=headers
    )
    assert res.status_code == 200
    assert res.json()["version"] == 2 and res.json()["weight_kg"] == 70
    assert audits[-1]["action"] == "profile.update"
    assert audits[-1]["meta"] == {"fields": ["allergies", "weight_kg"]}


async def test_stale_version_is_409_with_server_copy(
    db_client: AsyncClient, make_user: MakeUser, audits: list[dict[str, Any]]
) -> None:
    headers = auth_header(await make_user())
    server = (await db_client.put(URL, json={**FULL, "version": 0}, headers=headers)).json()
    await db_client.put(URL, json={**FULL, "district": "Sylhet", "version": 1}, headers=headers)
    n_audits = len(audits)

    res = await db_client.put(
        URL, json={**FULL, "district": "Khulna", "version": 1}, headers=headers
    )
    assert res.status_code == 409
    error = res.json()["error"]
    assert error["code"] == "conflict"
    copy = error["details"]["server"]
    assert copy["version"] == 2 and copy["district"] == "Sylhet" and copy["id"] == server["id"]
    assert len(audits) == n_audits  # nothing written


async def test_create_with_nonzero_version_is_409(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    res = await db_client.put(
        URL, json={**FULL, "version": 3}, headers=auth_header(await make_user())
    )
    assert res.status_code == 409
    assert res.json()["error"]["details"] == {"server": None}


async def test_minimal_profile_and_defaults(db_client: AsyncClient, make_user: MakeUser) -> None:
    res = await db_client.put(URL, json={"version": 0}, headers=auth_header(await make_user()))
    body = res.json()
    assert res.status_code == 200
    assert body["age_years"] is None and body["bmi"] is None
    assert body["sex"] == "undisclosed" and body["preferred_reply_script"] == "mirror"
    assert body["known_conditions"] == [] and body["allergies"] == []


async def test_validation(db_client: AsyncClient, make_user: MakeUser) -> None:
    headers = auth_header(await make_user())
    bad_values: list[dict[str, Any]] = [
        {"phone": "+14155550123"},
        {"emergency_contact_phone": "12345"},
        {"date_of_birth": "2999-01-01"},
        {"height_cm": 5},
        {"weight_kg": 900},
        {"sex": "x"},
        {"preferred_reply_script": "fr"},
        {"known_conditions": ["x" * 101]},
        {"allergies": ["a"] * 31},
        {"version": -1},
        {"owner_id": str(uuid.uuid4())},  # unknown field
    ]
    for bad in bad_values:
        res = await db_client.put(URL, json={"version": 0, **bad}, headers=headers)
        assert res.status_code == 422, bad


async def test_users_only_see_their_own_profile(
    db_client: AsyncClient, make_user: MakeUser
) -> None:
    alice, bob = await make_user(), await make_user()
    await db_client.put(URL, json={**FULL, "version": 0}, headers=auth_header(alice))
    assert (await db_client.get(URL, headers=auth_header(bob))).status_code == 404
