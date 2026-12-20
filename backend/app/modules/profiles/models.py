import enum
import uuid
from datetime import date

from sqlalchemy import Date, Float, ForeignKey, String, Uuid
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, SyncMixin, Timestamps, UUIDPk, pg_enum


class Sex(enum.StrEnum):
    FEMALE = "female"
    MALE = "male"
    OTHER = "other"
    UNDISCLOSED = "undisclosed"


class ReplyScript(enum.StrEnum):
    BN = "bn"
    BANGLISH = "banglish"
    EN = "en"
    MIRROR = "mirror"  # answer in whatever script the patient wrote in


class PatientProfile(UUIDPk, SyncMixin, Timestamps, Base):
    __tablename__ = "patient_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    # Same value as user_id; the sync engine (Phase 3) filters every table by owner_id.
    owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    full_name: Mapped[str | None] = mapped_column(String(120))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    sex: Mapped[Sex] = mapped_column(
        pg_enum(Sex, "profile_sex"), default=Sex.UNDISCLOSED, server_default="undisclosed"
    )
    height_cm: Mapped[float | None] = mapped_column(Float)
    weight_kg: Mapped[float | None] = mapped_column(Float)
    district: Mapped[str | None] = mapped_column(String(64))
    phone: Mapped[str | None] = mapped_column(String(16))
    emergency_contact_name: Mapped[str | None] = mapped_column(String(120))
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(16))
    # Patient-entered, in their own words: never a diagnosis made by ArogyaX.
    known_conditions: Mapped[list[str]] = mapped_column(
        ARRAY(String(100)), default=list, server_default="{}"
    )
    allergies: Mapped[list[str]] = mapped_column(
        ARRAY(String(100)), default=list, server_default="{}"
    )
    preferred_reply_script: Mapped[ReplyScript] = mapped_column(
        pg_enum(ReplyScript, "reply_script"),
        default=ReplyScript.MIRROR,
        server_default="mirror",
    )
