import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, String, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, pg_enum, utcnow


class ChangeOp(enum.StrEnum):
    UPSERT = "upsert"
    DELETE = "delete"


class ChangeLog(Base):
    """One row per change to a syncable row; `seq` is the pull cursor. Holds ids only, no data."""

    __tablename__ = "change_log"
    __table_args__ = (Index("ix_change_log_owner_seq", "owner_id", "seq"),)

    seq: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    table_name: Mapped[str] = mapped_column(String(64))
    row_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    op: Mapped[ChangeOp] = mapped_column(pg_enum(ChangeOp, "change_op"))
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )


class ProcessedOp(Base):
    """Ops already applied, so a resend is a no-op. `result` = {"version": n}; never row data."""

    __tablename__ = "processed_ops"

    op_id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now()
    )
