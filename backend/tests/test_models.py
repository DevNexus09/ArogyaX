from sqlalchemy import String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.models.base import SyncMixin, Timestamps, UUIDPk


class _Base(DeclarativeBase):
    pass


class Thing(UUIDPk, Timestamps, SyncMixin, _Base):
    __tablename__ = "thing"
    name: Mapped[str] = mapped_column(String(20))


def test_mixins_add_sync_columns() -> None:
    cols = set(Thing.__table__.columns.keys())
    assert {"id", "created_at", "updated_at", "version", "deleted_at", "owner_id"} <= cols
    assert Thing.__table__.c.deleted_at.nullable
    assert Thing.__table__.c.owner_id.nullable


def test_id_default_is_uuid7() -> None:
    default = Thing.__table__.c.id.default
    assert default is not None
    assert default.arg(None).version == 7  # type: ignore[union-attr]


def test_timestamps_are_timezone_aware() -> None:
    assert Thing.__table__.c.created_at.type.timezone  # type: ignore[attr-defined]
    assert Thing.__table__.c.updated_at.type.timezone  # type: ignore[attr-defined]


def test_version_defaults_to_one() -> None:
    assert Thing.__table__.c.version.default.arg == 1  # type: ignore[union-attr]
