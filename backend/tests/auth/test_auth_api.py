import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.users.models import RefreshToken, User, UserStatus
from tests.auth.helpers import PASSWORD, Mail, login, register, register_verified, token_from

EMAIL = "rahim@example.com"


async def _user(db: AsyncSession, email: str = EMAIL) -> User:
    db.expire_all()
    return (await db.execute(select(User).where(User.email == email))).scalar_one()


# --- register ---------------------------------------------------------------


async def test_register_creates_pending_user_and_sends_verification(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    res = await register(db_client, EMAIL)
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == EMAIL
    assert body["role"] == "patient"
    assert body["status"] == "pending_verification"
    assert body["locale"] == "en"
    assert "password_hash" not in body

    user = await _user(db_session)
    assert user.password_hash.startswith("$argon2id$")
    assert len(outbox) == 1 and outbox[0].to == EMAIL
    assert token_from(outbox[0])


async def test_register_duplicate_email_is_409_case_insensitive(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    assert (await register(db_client, EMAIL)).status_code == 201
    res = await register(db_client, "Rahim@Example.com")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "conflict"


async def test_register_rejects_weak_passwords(db_client: AsyncClient, outbox: list[Mail]) -> None:
    for weak in ("short1", "1234567890", "Password123", EMAIL):
        res = await register(db_client, EMAIL, password=weak)
        assert res.status_code == 422, weak
        assert weak not in res.text  # the password is never echoed back
    assert outbox == []


async def test_register_defaults_locale_to_bn(db_client: AsyncClient, outbox: list[Mail]) -> None:
    res = await db_client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PASSWORD})
    assert res.status_code == 201
    assert res.json()["locale"] == "bn"


# --- verify email -----------------------------------------------------------


async def test_verify_email_activates_user(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register(db_client, EMAIL)
    res = await db_client.post("/api/v1/auth/verify-email", json={"token": token_from(outbox[0])})
    assert res.status_code == 200
    assert res.json()["status"] == "active"
    user = await _user(db_session)
    assert user.status == UserStatus.ACTIVE
    assert user.email_verified_at is not None


async def test_verify_email_rejects_bad_token(db_client: AsyncClient) -> None:
    res = await db_client.post("/api/v1/auth/verify-email", json={"token": "not-a-token"})
    assert res.status_code == 400


async def test_access_token_cannot_be_used_as_verify_token(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    access = (await login(db_client, EMAIL)).json()["access_token"]
    res = await db_client.post("/api/v1/auth/verify-email", json={"token": access})
    assert res.status_code == 400


# --- login ------------------------------------------------------------------


async def test_login_success_returns_tokens_and_user(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    res = await login(db_client, EMAIL)
    assert res.status_code == 200
    body = res.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["expires_in"] == 15 * 60
    assert body["user"]["email"] == EMAIL


async def test_login_wrong_password_and_unknown_email_look_the_same(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    wrong = await login(db_client, EMAIL, password="wrong-password-123")
    unknown = await login(db_client, "nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


async def test_login_unverified_email_is_403(db_client: AsyncClient, outbox: list[Mail]) -> None:
    await register(db_client, EMAIL)
    res = await login(db_client, EMAIL)
    assert res.status_code == 403


async def test_lockout_after_five_failures(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    for _ in range(5):
        assert (await login(db_client, EMAIL, password="wrong-password-123")).status_code == 401
    user = await _user(db_session)
    assert user.locked_until is not None and user.locked_until > datetime.now(UTC)
    # Even the right password is refused while locked, with the same generic error.
    res = await login(db_client, EMAIL)
    assert res.status_code == 401


async def test_locked_account_unlocks_after_lock_expires(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    locked = update(User).where(User.email == EMAIL)
    await db_session.execute(locked.values(locked_until=datetime.now(UTC) + timedelta(minutes=5)))
    assert (await login(db_client, EMAIL)).status_code == 401

    await db_session.execute(locked.values(locked_until=datetime.now(UTC) - timedelta(seconds=1)))
    assert (await login(db_client, EMAIL)).status_code == 200
    user = await _user(db_session)
    assert user.failed_login_count == 0 and user.locked_until is None


# --- refresh / logout -------------------------------------------------------


async def test_refresh_rotates_token(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    first = (await login(db_client, EMAIL)).json()["refresh_token"]

    res = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert res.status_code == 200
    second = res.json()["refresh_token"]
    assert second != first and res.json()["access_token"]

    db_session.expire_all()
    rows = (await db_session.execute(select(RefreshToken))).scalars().all()
    old = next(r for r in rows if r.revoked_at is not None)
    new = next(r for r in rows if r.revoked_at is None)
    assert old.replaced_by == new.id and old.family_id == new.family_id
    assert new.device_label == "test phone"


async def test_refresh_reuse_revokes_whole_family(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    first = (await login(db_client, EMAIL)).json()["refresh_token"]
    second = (await db_client.post("/api/v1/auth/refresh", json={"refresh_token": first})).json()[
        "refresh_token"
    ]

    reuse = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert reuse.status_code == 401
    # The thief's reuse also kills the legitimate newer token.
    res = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": second})
    assert res.status_code == 401

    db_session.expire_all()
    rows = (await db_session.execute(select(RefreshToken))).scalars().all()
    assert rows and all(r.revoked_at is not None for r in rows)


async def test_refresh_repeated_after_a_lost_answer(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    first = (await login(db_client, EMAIL)).json()["refresh_token"]
    url = "/api/v1/auth/refresh"
    body = {"refresh_token": first, "request_id": str(uuid.uuid4())}

    lost = (await db_client.post(url, json=body)).json()["refresh_token"]
    again = await db_client.post(url, json=body)
    assert again.status_code == 200
    # The answer that never arrived is dead; using it counts as reuse.
    assert (await db_client.post(url, json={"refresh_token": lost})).status_code == 401
    token = again.json()["refresh_token"]
    assert (await db_client.post(url, json={"refresh_token": token})).status_code == 401


@pytest.mark.parametrize("other_id", [None, "0190aaaa-0000-7000-8000-000000000009"])
async def test_refresh_reuse_without_the_same_request_id_is_theft(
    db_client: AsyncClient, outbox: list[Mail], other_id: str | None
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    first = (await login(db_client, EMAIL)).json()["refresh_token"]
    url = "/api/v1/auth/refresh"
    body = {"refresh_token": first, "request_id": str(uuid.uuid4())}
    second = (await db_client.post(url, json=body)).json()["refresh_token"]
    assert (await db_client.post(url, json={**body, "request_id": other_id})).status_code == 401
    assert (await db_client.post(url, json={"refresh_token": second})).status_code == 401


async def test_refresh_cannot_be_repeated_once_the_new_token_was_used(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    first = (await login(db_client, EMAIL)).json()["refresh_token"]
    url = "/api/v1/auth/refresh"
    body = {"refresh_token": first, "request_id": str(uuid.uuid4())}
    second = (await db_client.post(url, json=body)).json()["refresh_token"]
    assert (await db_client.post(url, json={"refresh_token": second})).status_code == 200
    assert (await db_client.post(url, json=body)).status_code == 401


async def test_refresh_unknown_or_expired_token_is_401(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    res = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": "nope"})
    assert res.status_code == 401

    await register_verified(db_client, outbox, EMAIL)
    token = (await login(db_client, EMAIL)).json()["refresh_token"]
    past = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.execute(update(RefreshToken).values(expires_at=past))
    res = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": token})
    assert res.status_code == 401


async def test_logout_revokes_refresh_token(db_client: AsyncClient, outbox: list[Mail]) -> None:
    await register_verified(db_client, outbox, EMAIL)
    token = (await login(db_client, EMAIL)).json()["refresh_token"]
    res = await db_client.post("/api/v1/auth/logout", json={"refresh_token": token})
    assert res.status_code == 204
    res = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": token})
    assert res.status_code == 401
    # Logging out twice (or with junk) is harmless.
    res = await db_client.post("/api/v1/auth/logout", json={"refresh_token": "junk"})
    assert res.status_code == 204


# --- /me --------------------------------------------------------------------


async def test_me_requires_token(db_client: AsyncClient) -> None:
    res = await db_client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"
    res = await db_client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"})
    assert res.status_code == 401


async def test_me_returns_current_user(db_client: AsyncClient, outbox: list[Mail]) -> None:
    await register_verified(db_client, outbox, EMAIL)
    access = (await login(db_client, EMAIL)).json()["access_token"]
    res = await db_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert res.status_code == 200
    assert res.json()["email"] == EMAIL


async def test_me_expired_access_token_is_401(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    user = await _user(db_session)
    now = datetime.now(UTC)
    expired = jwt.encode(
        {
            "sub": str(user.id),
            "role": "patient",
            "typ": "access",
            "jti": "x",
            "iat": now - timedelta(minutes=30),
            "exp": now - timedelta(minutes=15),
        },
        get_settings().jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    res = await db_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert res.status_code == 401


async def test_me_suspended_user_is_403(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    access = (await login(db_client, EMAIL)).json()["access_token"]
    await db_session.execute(
        update(User).where(User.email == EMAIL).values(status=UserStatus.SUSPENDED)
    )
    res = await db_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert res.status_code == 403
