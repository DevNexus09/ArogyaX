"""Which tables sync, and by which rules (design §7). Later phases add a register_syncable() call
in app/modules/sync/tables.py."""

import enum
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel
from sqlalchemy import ColumnElement

from app.models.base import Base
from app.modules.users.models import User


class SyncPolicy(enum.StrEnum):
    PATIENT_EDITABLE = "patient_editable"  # owner edits; stale base_version -> conflict
    APPEND_ONLY = "append_only"  # owner inserts; never updated, never conflicts
    CLINICIAN_AUTHORED = "clinician_authored"  # clients only pull
    SERVER_AUTHORITATIVE = "server_authoritative"  # clients only pull


Visibility = Callable[[User], ColumnElement[bool]]


@dataclass(frozen=True)
class Syncable:
    # Any: the registry holds different models that share SyncMixin + UUIDPk + Timestamps, which
    # cannot be written as one type without a Protocol that SQLAlchemy's Mapped[] does not satisfy.
    model: Any
    policy: SyncPolicy
    schema: type[BaseModel]  # validates a pushed payload, and shapes the row sent to clients
    visible_to: Visibility
    audit_entity: str
    singleton: bool = False  # one row per user, never deleted by sync (the patient profile)
    new_row: Callable[[User], dict[str, Any]] = lambda user: {}  # extra columns on insert

    @property
    def name(self) -> str:
        return str(self.model.__tablename__)


_REGISTRY: dict[str, Syncable] = {}


def register_syncable(
    model: type[Base],
    policy: SyncPolicy,
    pydantic_schema: type[BaseModel],
    visible_to: Visibility,
    *,
    audit_entity: str,
    singleton: bool = False,
    new_row: Callable[[User], dict[str, Any]] = lambda user: {},
) -> Syncable:
    entry = Syncable(
        model,
        policy,
        pydantic_schema,
        visible_to,
        audit_entity,
        singleton=singleton,
        new_row=new_row,
    )
    _REGISTRY[entry.name] = entry
    return entry


def get_syncable(table: str) -> Syncable | None:
    return _REGISTRY.get(table)


def all_syncables() -> list[Syncable]:
    return list(_REGISTRY.values())
