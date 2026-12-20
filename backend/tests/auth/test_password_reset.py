import re
import uuid
from datetime import timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import security
from app.modules.audit.models import AuditLog
from app.modules.users.models import RefreshToken, User
from tests.auth.helpers import PASSWORD, Mail, login, register, register_verified

EMAIL = "reset@example.com"
NEW = "papaya-guava-lychee-7"
FORGOT = "/api/v1/auth/forgot-password"
RESET = "/api/v1/auth/reset-password"


def _reset_token(mail: Mail) -> str:
    match = re.search(r"reset-password\?token=([\w\-.]+)", mail.text)
    assert match, mail.text
    return match.group(1)


async def _forgot(client: AsyncClient, email: str) -> int:
    return (await client.post(FORGOT, json={"email": email})).status_code


async def test_forgot_password_is_202_for_known_and_unknown_emails(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    sent_before = len(outbox)
    assert await _forgot(db_client, EMAIL) == 202
    assert await _forgot(db_client, "nobody@example.com") == 202
    assert len(outbox) == sent_before + 1  # only the real account gets mail
    assert outbox[-1].to == EMAIL and _reset_token(outbox[-1])


async def test_unverified_account_gets_no_reset_mail(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register(db_client, EMAIL)
    sent = len(outbox)
    assert await _forgot(db_client, EMAIL) == 202
    assert len(outbox) == sent


async def test_reset_changes_password_and_revokes_every_session(
    db_client: AsyncClient, db_session: AsyncSession, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    phone = (await login(db_client, EMAIL)).json()["refresh_token"]
    await login(db_client, EMAIL)  # a second device
    await _forgot(db_client, EMAIL)

    res = await db_client.post(RESET, json={"token": _reset_token(outbox[-1]), "new_password": NEW})
    assert res.status_code == 204

    assert (await login(db_client, EMAIL, password=PASSWORD)).status_code == 401
    assert (await login(db_client, EMAIL, password=NEW)).status_code == 200
    res = await db_client.post("/api/v1/auth/refresh", json={"refresh_token": phone})
    assert res.status_code == 401

    user = (await db_session.scalars(select(User).where(User.email == EMAIL))).one()
    old_tokens = (
        await db_session.scalars(
            select(RefreshToken)
            .where(RefreshToken.user_id == user.id)
            .order_by(RefreshToken.created_at)
        )
    ).all()
    assert all(t.revoked_at is not None for t in old_tokens[:2])  # pre-reset devices
    audit = (await db_session.scalars(select(AuditLog).where(AuditLog.entity_id == user.id))).all()
    assert [a.action for a in audit] == ["user.password_reset"]


async def test_reset_token_is_single_use(db_client: AsyncClient, outbox: list[Mail]) -> None:
    await register_verified(db_client, outbox, EMAIL)
    await _forgot(db_client, EMAIL)
    token = _reset_token(outbox[-1])
    assert (
        await db_client.post(RESET, json={"token": token, "new_password": NEW})
    ).status_code == 204
    again = await db_client.post(
        RESET, json={"token": token, "new_password": "kiwi-melon-banana-8"}
    )
    assert again.status_code == 400


async def test_reset_token_expires_after_30_minutes(
    db_client: AsyncClient, outbox: list[Mail], monkeypatch: pytest.MonkeyPatch
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    monkeypatch.setattr(security, "_RESET_TOKEN_TTL", timedelta(seconds=-1))
    await _forgot(db_client, EMAIL)
    res = await db_client.post(RESET, json={"token": _reset_token(outbox[-1]), "new_password": NEW})
    assert res.status_code == 400


async def test_reset_rejects_bad_tokens_and_weak_passwords(
    db_client: AsyncClient, outbox: list[Mail]
) -> None:
    await register_verified(db_client, outbox, EMAIL)
    access = (await login(db_client, EMAIL)).json()["access_token"]
    for token in ("garbage", access):  # an access token is not a reset token
        res = await db_client.post(RESET, json={"token": token, "new_password": NEW})
        assert res.status_code == 400

    await _forgot(db_client, EMAIL)
    token = _reset_token(outbox[-1])
    for weak in ("short", "qwertyuiop", EMAIL):
        res = await db_client.post(RESET, json={"token": token, "new_password": weak})
        assert res.status_code == 422, weak
    # The token survives a rejected attempt.
    assert (
        await db_client.post(RESET, json={"token": token, "new_password": NEW})
    ).status_code == 204


def test_reset_token_fingerprint_changes_with_password() -> None:
    uid = uuid.uuid4()
    token = security.create_reset_token(uid, "$argon2id$old")
    assert security.decode_reset_token(token, "$argon2id$old") == uid
    with pytest.raises(jwt.InvalidTokenError):
        security.decode_reset_token(token, "$argon2id$new")
