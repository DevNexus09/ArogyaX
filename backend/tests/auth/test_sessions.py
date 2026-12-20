import uuid
from typing import Any

from httpx import AsyncClient

from tests.auth.helpers import Mail, login, register_verified

URL = "/api/v1/me/sessions"


async def _two_devices(client: AsyncClient, outbox: list[Mail], email: str) -> list[Any]:
    await register_verified(client, outbox, email)
    phone = (await login(client, email)).json()
    laptop = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "correct-horse-battery-9", "device_label": "laptop"},
        )
    ).json()
    return [phone, laptop]


def _auth(tokens: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_sessions_require_token(db_client: AsyncClient) -> None:
    assert (await db_client.get(URL)).status_code == 401
    assert (await db_client.post(f"{URL}/revoke-all")).status_code == 401
    assert (await db_client.delete(f"{URL}/{uuid.uuid4()}")).status_code == 401


async def test_list_shows_one_entry_per_family(db_client: AsyncClient, outbox: list[Mail]) -> None:
    phone, _ = await _two_devices(db_client, outbox, "s1@example.com")
    # Rotating keeps the same family: still two sessions, and last_used_at moves forward.
    rotated = (
        await db_client.post("/api/v1/auth/refresh", json={"refresh_token": phone["refresh_token"]})
    ).json()
    sessions = (await db_client.get(URL, headers=_auth(rotated))).json()
    assert sorted(s["device_label"] for s in sessions) == ["laptop", "test phone"]
    phone_session = next(s for s in sessions if s["device_label"] == "test phone")
    assert phone_session["last_used_at"] > phone_session["created_at"]
    assert set(phone_session) == {"family_id", "device_label", "created_at", "last_used_at"}


async def test_revoke_one_session(db_client: AsyncClient, outbox: list[Mail]) -> None:
    phone, laptop = await _two_devices(db_client, outbox, "s2@example.com")
    sessions = (await db_client.get(URL, headers=_auth(phone))).json()
    laptop_family = next(s["family_id"] for s in sessions if s["device_label"] == "laptop")

    assert (
        await db_client.delete(f"{URL}/{laptop_family}", headers=_auth(phone))
    ).status_code == 204
    res = await db_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": laptop["refresh_token"]}
    )
    assert res.status_code == 401
    res = await db_client.post(
        "/api/v1/auth/refresh", json={"refresh_token": phone["refresh_token"]}
    )
    assert res.status_code == 200
    remaining = (await db_client.get(URL, headers=_auth(phone))).json()
    assert [s["device_label"] for s in remaining] == ["test phone"]


async def test_cannot_revoke_someone_elses_session(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    alice, _ = await _two_devices(db_client, outbox, "alice@example.com")
    bob, _ = await _two_devices(db_client, outbox, "bob@example.com")
    bob_family = (await db_client.get(URL, headers=_auth(bob))).json()[0]["family_id"]
    assert (await db_client.delete(f"{URL}/{bob_family}", headers=_auth(alice))).status_code == 404
    assert (
        await db_client.delete(f"{URL}/{uuid.uuid4()}", headers=_auth(alice))
    ).status_code == 404
    assert len((await db_client.get(URL, headers=_auth(bob))).json()) == 2


async def test_revoke_all(db_client: AsyncClient, outbox: list[Mail]) -> None:
    phone, laptop = await _two_devices(db_client, outbox, "s3@example.com")
    assert (await db_client.post(f"{URL}/revoke-all", headers=_auth(phone))).status_code == 204
    for device in (phone, laptop):
        res = await db_client.post(
            "/api/v1/auth/refresh", json={"refresh_token": device["refresh_token"]}
        )
        assert res.status_code == 401
    assert (await db_client.get(URL, headers=_auth(phone))).json() == []
