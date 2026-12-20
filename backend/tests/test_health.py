from httpx import ASGITransport, AsyncClient

from app.core.db import build_engine, get_engine
from app.main import create_app


async def test_health_ok_with_db(db_client: AsyncClient) -> None:
    r = await db_client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert isinstance(body["version"], str) and body["version"]


async def test_health_reports_db_down() -> None:
    app = create_app()
    dead = build_engine("postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none")
    app.dependency_overrides[get_engine] = lambda: dead
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/api/v1/health")
    await dead.dispose()
    assert r.status_code == 200
    assert r.json()["db"] == "down"


async def test_unknown_route_uses_error_envelope(client: AsyncClient) -> None:
    r = await client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "not_found"
    assert isinstance(err["message"], str)
    assert "details" in err


async def test_validation_error_uses_error_envelope() -> None:
    app = create_app()

    @app.get("/api/v1/_test/items/{item_id}")
    async def _item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.get("/api/v1/_test/items/not-a-number")
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert isinstance(err["details"], list) and err["details"]


async def test_request_id_is_echoed_or_generated(client: AsyncClient) -> None:
    r = await client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "abc-123"})
    assert r.headers["x-request-id"] == "abc-123"
    r2 = await client.get("/api/v1/does-not-exist")
    assert r2.headers["x-request-id"]
