import hashlib
import uuid
from email.message import EmailMessage
from typing import Any

import jwt
import pytest

from app.core import mailer
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_email_token,
    decode_access_token,
    decode_email_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.modules.auth.passwords import password_problem


def test_password_hash_roundtrip_uses_argon2id() -> None:
    hashed = hash_password("a-long-secret-1")
    assert hashed.startswith("$argon2id$")
    assert verify_password("a-long-secret-1", hashed)
    assert not verify_password("another-secret", hashed)
    assert not verify_password("a-long-secret-1", "not-a-hash")


def test_access_token_roundtrip() -> None:
    uid = uuid.uuid4()
    claims = decode_access_token(create_access_token(uid, "doctor"))
    assert claims["sub"] == str(uid) and claims["role"] == "doctor"
    assert claims["exp"] - claims["iat"] == 15 * 60
    assert claims["jti"]


def test_tokens_are_not_interchangeable() -> None:
    uid = uuid.uuid4()
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(create_email_token(uid))
    with pytest.raises(jwt.InvalidTokenError):
        decode_email_token(create_access_token(uid, "patient"))
    assert decode_email_token(create_email_token(uid)) == uid


def test_new_refresh_token_returns_raw_and_sha256() -> None:
    raw, hashed = new_refresh_token()
    assert len(raw) >= 40
    assert hashed == hashlib.sha256(raw.encode()).hexdigest() == hash_token(raw)
    assert new_refresh_token()[0] != raw


@pytest.mark.parametrize(
    ("password", "ok"),
    [
        ("short", False),
        ("qwertyuiop", False),
        ("PASSWORD1234", False),  # common list match ignores case
        ("me@example.com", False),
        ("ME@EXAMPLE.COM", False),
        ("mango-jackfruit-42", True),
    ],
)
def test_password_policy(password: str, ok: bool) -> None:
    assert (password_problem(password, "me@example.com") is None) is ok


async def test_send_email_uses_smtp_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[EmailMessage, dict[str, Any]]] = []

    async def fake_send(message: EmailMessage, **kwargs: Any) -> None:
        calls.append((message, kwargs))

    monkeypatch.setattr(mailer.aiosmtplib, "send", fake_send)
    await mailer.send_email("a@example.com", "Hi", "plain", html="<p>html</p>")
    message, kwargs = calls[0]
    assert message["To"] == "a@example.com" and message["Subject"] == "Hi"
    assert message.is_multipart()
    settings = get_settings()
    assert (kwargs["hostname"], kwargs["port"]) == (settings.smtp_host, settings.smtp_port)
