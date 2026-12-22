from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.http import MAX_BODY_BYTES
from tests.auth.helpers import Mail, login
from tests.conftest import MakeUser, auth_header

ORIGIN = get_settings().cors_origins[0]


# --- rate limits ------------------------------------------------------------


async def test_login_limit_is_10_per_minute_per_ip(db_client: AsyncClient) -> None:
    for _ in range(10):
        assert (await login(db_client, "nobody@example.com")).status_code == 401
    res = await login(db_client, "nobody@example.com")
    assert res.status_code == 429
    assert res.json()["error"]["code"] == "rate_limited"
    assert res.headers["retry-after"]


async def test_register_limit_is_5_per_minute(db_client: AsyncClient, outbox: list[Mail]) -> None:
    # Counted after validation: a 422 costs nothing, so only well-formed attempts use the budget.
    body = {"email": "limit@example.com", "password": "mango-jackfruit-42"}
    codes = [
        (await db_client.post("/api/v1/auth/register", json=body)).status_code for _ in range(6)
    ]
    assert codes == [201, 409, 409, 409, 409, 429]


async def test_forgot_password_limit_is_3_per_minute(db_client: AsyncClient) -> None:
    for _ in range(3):
        res = await db_client.post("/api/v1/auth/forgot-password", json={"email": "a@example.com"})
        assert res.status_code == 202
    res = await db_client.post("/api/v1/auth/forgot-password", json={"email": "a@example.com"})
    assert res.status_code == 429


async def test_default_limit_is_per_user(db_client: AsyncClient, make_user: MakeUser) -> None:
    alice, bob = auth_header(await make_user()), auth_header(await make_user())
    for _ in range(120):
        assert (await db_client.get("/api/v1/auth/me", headers=alice)).status_code == 200
    assert (await db_client.get("/api/v1/auth/me", headers=alice)).status_code == 429
    # Same IP, different user: own budget.
    assert (await db_client.get("/api/v1/auth/me", headers=bob)).status_code == 200


async def test_health_checks_do_not_use_up_the_shared_ip_budget(db_client: AsyncClient) -> None:
    """Every open app polls /health without a token, and many share one carrier address."""
    for _ in range(121):
        res = await db_client.get("/api/v1/health")
    assert res.status_code == 429  # still limited, on its own counter
    assert (await login(db_client, "nobody@example.com")).status_code == 401


# --- CORS -------------------------------------------------------------------


async def _preflight(client: AsyncClient, origin: str) -> dict[str, str]:
    res = await client.options(
        "/api/v1/auth/me",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    return dict(res.headers)


async def test_cors_allows_frontend_origin_without_credentials(client: AsyncClient) -> None:
    headers = await _preflight(client, ORIGIN)
    assert headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in headers


async def test_cors_blocks_other_origins(client: AsyncClient) -> None:
    headers = await _preflight(client, "https://evil.example.com")
    assert "access-control-allow-origin" not in headers


# --- headers ----------------------------------------------------------------


async def test_security_headers(client: AsyncClient) -> None:
    res = await client.get("/openapi.json")  # no DB needed
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in res.headers["permissions-policy"]
    assert "server" not in res.headers
    assert "strict-transport-security" not in res.headers  # development


async def test_hsts_only_in_production(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    res = await client.get("/openapi.json")  # no DB needed
    assert res.headers["strict-transport-security"].startswith("max-age=31536000")


# --- body size --------------------------------------------------------------


async def test_body_over_1mb_is_413(client: AsyncClient) -> None:
    big = b"x" * (MAX_BODY_BYTES + 1)
    res = await client.post(
        "/api/v1/auth/login", content=big, headers={"Content-Type": "application/json"}
    )
    # FastAPI rejects a too-large Content-Length before our middleware: plain-text 413.
    assert res.status_code == 413


async def test_chunked_body_over_1mb_is_413(client: AsyncClient) -> None:
    async def chunks() -> AsyncIterator[bytes]:  # no Content-Length header
        for _ in range(3):
            yield b"x" * (MAX_BODY_BYTES // 2)

    res = await client.post(
        "/api/v1/auth/login", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "payload_too_large"


async def test_normal_body_passes(client: AsyncClient) -> None:
    res = await client.post("/api/v1/auth/login", json={"email": "bad"})
    assert res.status_code == 422  # reached validation, not blocked
