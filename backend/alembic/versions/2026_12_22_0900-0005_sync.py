"""sync: change log, processed ops, personal notes

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "change_log",
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("table_name", sa.String(length=64), nullable=False),
        sa.Column("row_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("op", sa.Enum("upsert", "delete", name="change_op"), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("seq", name=op.f("pk_change_log")),
    )
    op.create_index("ix_change_log_owner_seq", "change_log", ["owner_id", "seq"], unique=False)
    op.create_table(
        "processed_ops",
        sa.Column("op_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_processed_ops_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("op_id", name=op.f("pk_processed_ops")),
    )
    op.create_index(op.f("ix_processed_ops_user_id"), "processed_ops", ["user_id"], unique=False)
    op.create_table(
        "personal_notes",
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "tags", postgresql.ARRAY(sa.String(length=50)), server_default="{}", nullable=False
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
            name=op.f("fk_personal_notes_owner_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_personal_notes")),
    )
    op.create_index(
        op.f("ix_personal_notes_owner_id"), "personal_notes", ["owner_id"], unique=False
    )
    # Profiles saved before sync existed have no change_log row, so no device would ever pull them.
    op.execute(
        "INSERT INTO change_log (table_name, row_id, owner_id, op) "
        "SELECT 'patient_profiles', id, owner_id, 'upsert' FROM patient_profiles ORDER BY id"
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_personal_notes_owner_id"), table_name="personal_notes")
    op.drop_table("personal_notes")
    op.drop_index(op.f("ix_processed_ops_user_id"), table_name="processed_ops")
    op.drop_table("processed_ops")
    op.drop_index("ix_change_log_owner_seq", table_name="change_log")
    op.drop_table("change_log")
    op.execute("DROP TYPE IF EXISTS change_op")
