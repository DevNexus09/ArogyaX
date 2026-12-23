import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPk, pg_enum, utcnow


class ContentItemType(enum.StrEnum):
    SYMPTOM = "symptom"
    SAFETY_RULE = "safety_rule"
    WORKFLOW = "workflow"
    TEMPLATE = "template"
    GUIDANCE = "guidance"
    CONSENT_TEXT = "consent_text"


class Decision(enum.StrEnum):
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"


class ContentPackStatus(enum.StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    RETIRED = "retired"


class ContentItem(UUIDPk, Base):
    """One reviewable thing. Its review status is the latest decision on its current version."""

    __tablename__ = "content_items"
    __table_args__ = (UniqueConstraint("item_type", "item_key", name="uq_content_items_type_key"),)

    item_type: Mapped[ContentItemType] = mapped_column(
        pg_enum(ContentItemType, "content_item_type")
    )
    item_key: Mapped[str] = mapped_column(String(128))
    current_hash: Mapped[str] = mapped_column(String(64))
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentVersion(UUIDPk, Base):
    __tablename__ = "content_versions"
    __table_args__ = (UniqueConstraint("item_id", "hash", name="uq_content_versions_item_hash"),)

    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_items.id"))
    hash: Mapped[str] = mapped_column(String(64))
    # The JSON item itself; guidance and consent texts: {frontmatter, markdown, lang}.
    body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    source_commit: Mapped[str | None] = mapped_column(String(64))


class ReviewDecision(UUIDPk, Base):
    """Append-only: one row per decision; the latest one on a version wins."""

    __tablename__ = "review_decisions"
    __table_args__ = (
        UniqueConstraint("version_id", "decided_at", name="uq_review_decisions_version_at"),
    )

    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_versions.id"))
    # Null for decisions loaded from content/approvals: that reviewer may have no account here.
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Copied at decision time: later profile edits must not rewrite who approved what.
    reviewer_name: Mapped[str] = mapped_column(String(120))
    reviewer_bmdc_no: Mapped[str] = mapped_column(String(32))
    decision: Mapped[Decision] = mapped_column(pg_enum(Decision, "review_decision"))
    comment: Mapped[str] = mapped_column(Text, default="", server_default="")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ContentPack(UUIDPk, Base):
    __tablename__ = "content_packs"

    version: Mapped[str] = mapped_column(String(32), unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    url: Mapped[str] = mapped_column(Text)
    item_count: Mapped[int] = mapped_column(Integer)
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[ContentPackStatus] = mapped_column(
        pg_enum(ContentPackStatus, "content_pack_status"),
        default=ContentPackStatus.DRAFT,
        server_default="draft",
    )
