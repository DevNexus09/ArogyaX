import uuid
from typing import Any

from httpx import AsyncClient

from app.core.ids import uuid7
from app.modules.users.models import User
from tests.conftest import auth_header

PUSH = "/api/v1/sync/push"
PULL = "/api/v1/sync/pull"
NOTE = {"title": "Ask the doctor", "body": "since when?", "tags": ["visit"]}


def make_op(**overrides: Any) -> dict[str, Any]:
    op: dict[str, Any] = {
        "op_id": str(uuid7()),
        "table": "personal_notes",
        "row_id": str(uuid7()),
        "op": "upsert",
        "base_version": 0,
        "payload": NOTE,
    }
    op.update({k: str(v) if isinstance(v, uuid.UUID) else v for k, v in overrides.items()})
    return op


async def push(client: AsyncClient, user: User, *ops: dict[str, Any]) -> list[dict[str, Any]]:
    res = await client.post(PUSH, json={"ops": list(ops)}, headers=auth_header(user))
    assert res.status_code == 200, res.text
    results: list[dict[str, Any]] = res.json()["results"]
    assert [r["op_id"] for r in results] == [o["op_id"] for o in ops]
    return results


async def pull(client: AsyncClient, user: User, cursor: int = 0, limit: int = 500) -> Any:
    res = await client.get(
        PULL, params={"cursor": cursor, "limit": limit}, headers=auth_header(user)
    )
    assert res.status_code == 200, res.text
    return res.json()
