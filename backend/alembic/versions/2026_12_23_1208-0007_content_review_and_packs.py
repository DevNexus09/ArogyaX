"""content review: items, versions, decisions and packs; reviewer name and BMDC number

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "content_items",
        sa.Column(
            "item_type",
            sa.Enum(
                "symptom",
                "safety_rule",
                "workflow",
                "template",
                "guidance",
                "consent_text",
                name="content_item_type",
            ),
            nullable=False,
        ),
        sa.Column("item_key", sa.String(length=128), nullable=False),
        sa.Column("current_hash", sa.String(length=64), nullable=False),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_items")),
        sa.UniqueConstraint("item_type", "item_key", name="uq_content_items_type_key"),
    )
    op.create_table(
        "content_packs",
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column("built_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum("draft", "published", "retired", name="content_pack_status"),
            server_default="draft",
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_packs")),
        sa.UniqueConstraint("version", name=op.f("uq_content_packs_version")),
    )
    op.create_table(
        "content_versions",
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("hash", sa.String(length=64), nullable=False),
        sa.Column("body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_commit", sa.String(length=64), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"],
            ["content_items.id"],
            name=op.f("fk_content_versions_item_id_content_items"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_content_versions")),
        sa.UniqueConstraint("item_id", "hash", name="uq_content_versions_item_hash"),
    )
    op.create_table(
        "review_decisions",
        sa.Column("version_id", sa.Uuid(), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("reviewer_name", sa.String(length=120), nullable=False),
        sa.Column("reviewer_bmdc_no", sa.String(length=32), nullable=False),
        sa.Column(
            "decision",
            sa.Enum("approved", "changes_requested", name="review_decision"),
            nullable=False,
        ),
        sa.Column("comment", sa.Text(), server_default="", nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["reviewer_id"],
            ["users.id"],
            name=op.f("fk_review_decisions_reviewer_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["version_id"],
            ["content_versions.id"],
            name=op.f("fk_review_decisions_version_id_content_versions"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review_decisions")),
        sa.UniqueConstraint("version_id", "decided_at", name="uq_review_decisions_version_at"),
    )
    op.add_column("users", sa.Column("full_name", sa.String(length=120), nullable=True))
    op.add_column("users", sa.Column("bmdc_reg_no", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "bmdc_reg_no")
    op.drop_column("users", "full_name")
    op.drop_table("review_decisions")
    op.drop_table("content_versions")
    op.drop_table("content_packs")
    op.drop_table("content_items")
    for name in ("review_decision", "content_pack_status", "content_item_type"):
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
