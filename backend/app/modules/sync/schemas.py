import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_OPS = 200


class SyncOp(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op_id: uuid.UUID
    table: str = Field(max_length=64)
    row_id: uuid.UUID
    op: Literal["upsert", "delete"]
    base_version: int = Field(ge=0)  # the version the client edited; 0 = new row
    payload: dict[str, Any] | None = None  # validated against the table's own schema


class PushIn(BaseModel):
    ops: list[SyncOp] = Field(max_length=MAX_OPS)


class OpResult(BaseModel):
    op_id: uuid.UUID
    status: Literal["applied", "duplicate", "conflict", "rejected"]
    version: int | None = None  # the version this op produced (also when it is a duplicate)
    row: dict[str, Any] | None = None  # the current server row
    reason: str | None = None  # machine-readable, for "rejected"; names fields, never values


class PushOut(BaseModel):
    results: list[OpResult]


class Change(BaseModel):
    table: str
    row: dict[str, Any]  # deleted rows carry only id, version, updated_at and deleted_at


class PullOut(BaseModel):
    changes: list[Change]
    next_cursor: int
    has_more: bool


class SyncStatusOut(BaseModel):
    server_time: datetime
    latest_seq: int
