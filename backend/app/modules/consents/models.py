import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk, pg_enum, utcnow
from app.modules.users.models import Locale


class ConsentKind(enum.StrEnum):
    ONLINE_AI = "online_ai"
    VOICE_SERVER = "voice_server"
    RECORD_SHARE = "record_share"
    RESEARCH_FEEDBACK = "research_feedback"


class ConsentTextStatus(enum.StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    RETIRED = "retired"


_KIND = pg_enum(ConsentKind, "consent_kind")


class ConsentText(UUIDPk, Timestamps, Base):
    __tablename__ = "consent_texts"
    __table_args__ = (UniqueConstraint("kind", "version", "locale", name="uq_consent_texts_kvl"),)

    kind: Mapped[ConsentKind] = mapped_column(_KIND)
    version: Mapped[int] = mapped_column(Integer)
    locale: Mapped[Locale] = mapped_column(pg_enum(Locale, "user_locale"))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[ConsentTextStatus] = mapped_column(
        pg_enum(ConsentTextStatus, "consent_text_status"),
        default=ConsentTextStatus.DRAFT,
        server_default="draft",
    )


class Consent(UUIDPk, Base):
    """Append-only history: one row per grant or revoke. The latest row per kind wins."""

    __tablename__ = "consents"
    __table_args__ = (Index("ix_consents_user_kind_at", "user_id", "kind", "at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[ConsentKind] = mapped_column(_KIND)
    text_version: Mapped[int] = mapped_column(Integer)
    granted: Mapped[bool] = mapped_column(Boolean)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
