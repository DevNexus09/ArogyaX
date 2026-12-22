"""Quick end-to-end check of a running API: uv run python scripts/smoke.py http://localhost:8000

Read-only: it creates nothing. Used locally now and against staging/production in Phase 16
(there the WebSocket echo is not mounted in production; pass --no-ws).
"""

import argparse
import asyncio
import os
import sys
from collections.abc import Awaitable, Callable

import httpx
from websockets.asyncio.client import connect

ORIGIN = os.environ.get("FRONTEND_ORIGIN", "http://localhost:5173").split(",")[0].strip()


async def check_health(http: httpx.AsyncClient) -> str:
    body = (await http.get("/api/v1/health")).raise_for_status().json()
    assert body["status"] == "ok" and body["db"] == "ok", body
    return f"version {body['version']}"


async def check_cors(http: httpx.AsyncClient) -> str:
    res = await http.options(
        "/api/v1/auth/login",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert res.status_code == 200, res.status_code
    assert res.headers.get("access-control-allow-origin") == ORIGIN, dict(res.headers)
    return f"{ORIGIN} allowed"


async def check_bad_login(http: httpx.AsyncClient) -> str:
    res = await http.post(
        "/api/v1/auth/login", json={"email": "smoke@example.com", "password": "not-the-password"}
    )
    assert res.status_code == 401, res.status_code
    return "401 as expected"


async def check_ws(http: httpx.AsyncClient) -> str:
    url = str(http.base_url).replace("http", "ws", 1).rstrip("/") + "/api/v1/ws/echo"
    async with asyncio.timeout(10), connect(url) as ws:
        await ws.send("ping")
        assert await ws.recv() == "ping"
    return "echoed"


async def run(base_url: str, with_ws: bool) -> bool:
    checks: list[tuple[str, Callable[[httpx.AsyncClient], Awaitable[str]]]] = [
        ("health", check_health),
        ("CORS preflight", check_cors),
        ("bad login", check_bad_login),
    ]
    if with_ws:
        checks.append(("WebSocket echo", check_ws))
    ok = True
    async with httpx.AsyncClient(base_url=base_url, timeout=15) as http:
        for name, check in checks:
            try:
                print(f"PASS  {name}: {await check(http)}")
            except Exception as exc:  # report every check, then fail at the end
                ok = False
                print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
    return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("--no-ws", action="store_true", help="skip the WebSocket echo (production)")
    args = parser.parse_args()
    sys.exit(0 if asyncio.run(run(args.base_url, not args.no_ws)) else 1)
