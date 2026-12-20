"""patient profiles and consents

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(name: str, *values: str) -> postgresql.ENUM:
    # create_type=False: each type is created once below, not by every table that uses it.
    return postgresql.ENUM(*values, name=name, create_type=False)


CONSENT_KIND = _enum(
    "consent_kind", "online_ai", "voice_server", "record_share", "research_feedback"
)
CONSENT_TEXT_STATUS = _enum("consent_text_status", "draft", "in_review", "approved", "retired")
PROFILE_SEX = _enum("profile_sex", "female", "male", "other", "undisclosed")
REPLY_SCRIPT = _enum("reply_script", "bn", "banglish", "en", "mirror")
USER_LOCALE = _enum("user_locale", "bn", "en")  # created in 0002
NEW_ENUMS = (CONSENT_KIND, CONSENT_TEXT_STATUS, PROFILE_SEX, REPLY_SCRIPT)


def upgrade() -> None:
    for enum in NEW_ENUMS:
        enum.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "consent_texts",
        sa.Column("kind", CONSENT_KIND, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("locale", USER_LOCALE, nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", CONSENT_TEXT_STATUS, server_default="draft", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consent_texts")),
        sa.UniqueConstraint("kind", "version", "locale", name="uq_consent_texts_kvl"),
    )
    op.create_table(
        "consents",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("kind", CONSENT_KIND, nullable=False),
        sa.Column("text_version", sa.Integer(), nullable=False),
        sa.Column("granted", sa.Boolean(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_consents_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consents")),
    )
    op.create_index("ix_consents_user_kind_at", "consents", ["user_id", "kind", "at"], unique=False)
    op.create_table(
        "patient_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("sex", PROFILE_SEX, server_default="undisclosed", nullable=False),
        sa.Column("height_cm", sa.Float(), nullable=True),
        sa.Column("weight_kg", sa.Float(), nullable=True),
        sa.Column("district", sa.String(length=64), nullable=True),
        sa.Column("phone", sa.String(length=16), nullable=True),
        sa.Column("emergency_contact_name", sa.String(length=120), nullable=True),
        sa.Column("emergency_contact_phone", sa.String(length=16), nullable=True),
        sa.Column(
            "known_conditions",
            postgresql.ARRAY(sa.String(length=100)),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "allergies",
            postgresql.ARRAY(sa.String(length=100)),
            server_default="{}",
            nullable=False,
        ),
        sa.Column("preferred_reply_script", REPLY_SCRIPT, server_default="mirror", nullable=False),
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
            ["user_id"],
            ["users.id"],
            name=op.f("fk_patient_profiles_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patient_profiles")),
        sa.UniqueConstraint("user_id", name=op.f("uq_patient_profiles_user_id")),
    )
    op.create_index(
        op.f("ix_patient_profiles_owner_id"), "patient_profiles", ["owner_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_patient_profiles_owner_id"), table_name="patient_profiles")
    op.drop_table("patient_profiles")
    op.drop_index("ix_consents_user_kind_at", table_name="consents")
    op.drop_table("consents")
    op.drop_table("consent_texts")
    for enum in NEW_ENUMS:
        enum.drop(op.get_bind(), checkfirst=True)
