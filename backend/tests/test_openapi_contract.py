"""The OpenAPI document is the frontend's typed contract (Task 1.6): keep it complete."""

import re
from typing import Any

import pytest

from app.main import create_app

ERROR_REF = "#/components/schemas/ErrorOut"
SNAKE = re.compile(r"[a-z][a-z0-9]*(_[a-z0-9]+)*")


def _operations() -> list[tuple[str, str, dict[str, Any]]]:
    spec = create_app().openapi()
    return [
        (path, method, op)
        for path, item in spec["paths"].items()
        for method, op in item.items()
        if method in {"get", "post", "put", "patch", "delete"}
    ]


OPERATIONS = _operations()
IDS = [f"{m.upper()} {p}" for p, m, _ in OPERATIONS]


def test_operation_ids_are_unique_snake_case() -> None:
    ids = [op["operationId"] for _, _, op in OPERATIONS]
    assert len(ids) == len(set(ids)), ids
    assert all(SNAKE.fullmatch(i) for i in ids), ids


@pytest.mark.parametrize(("path", "method", "op"), OPERATIONS, ids=IDS)
def test_operation_is_documented(path: str, method: str, op: dict[str, Any]) -> None:
    assert op.get("tags"), "missing tags"
    responses = op["responses"]

    success = [code for code in responses if code.startswith("2")]
    assert len(success) == 1, responses
    if success[0] not in {"202", "204"}:  # bodies are typed
        assert responses[success[0]]["content"]["application/json"]["schema"]

    errors = {code: r for code, r in responses.items() if code[0] in "45"}
    assert "429" in errors, "every route is rate limited"
    for code, response in errors.items():
        schema = response["content"]["application/json"]["schema"]
        assert schema == {"$ref": ERROR_REF}, f"{code} must use the error envelope"


@pytest.mark.parametrize(("path", "method", "op"), OPERATIONS, ids=IDS)
def test_authenticated_routes_document_401_and_403(
    path: str, method: str, op: dict[str, Any]
) -> None:
    if op.get("security"):
        assert {"401", "403"} <= set(op["responses"]), path


def test_known_specific_errors_are_documented() -> None:
    by_id = {op["operationId"]: op["responses"] for _, _, op in OPERATIONS}
    assert "409" in by_id["register"]
    assert "409" in by_id["put_profile"]
    assert "404" in by_id["get_profile"]
    assert "404" in by_id["revoke_session"]
    assert {"404", "409"} <= set(by_id["update_user"])
    assert "400" in by_id["reset_password"]
