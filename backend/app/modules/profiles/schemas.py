import re
import uuid
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    field_validator,
)

from app.modules.profiles.models import ReplyScript, Sex

DHAKA = ZoneInfo("Asia/Dhaka")
_BD_MOBILE = re.compile(r"\+8801[3-9]\d{8}")


def normalize_bd_phone(raw: str) -> str:
    """Return a BD mobile number as E.164 (+8801XXXXXXXXX); accepts 01…, 8801…, spaces, dashes."""
    digits = re.sub(r"[\s\-()]", "", raw)
    if digits.startswith("01"):
        digits = "+88" + digits
    elif digits.startswith("8801"):
        digits = "+" + digits
    if not _BD_MOBILE.fullmatch(digits):
        raise ValueError("Must be a Bangladesh mobile number like +8801712345678")
    return digits


def age_years(dob: date | None, today: date) -> int | None:
    """Whole years. A 29 February birthday counts from 1 March in non-leap years."""
    if dob is None:
        return None
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def bmi(height_cm: float | None, weight_kg: float | None) -> float | None:
    if height_cm is None or weight_kg is None:
        return None
    metres = Decimal(str(height_cm)) / 100
    value = Decimal(str(weight_kg)) / (metres * metres)
    return float(value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _today_dhaka() -> date:
    return datetime.now(DHAKA).date()


def _past_date(value: date | None) -> date | None:
    if value is not None and not date(1900, 1, 1) <= value <= _today_dhaka():
        raise ValueError("Date of birth must be between 1900 and today")
    return value


def _clean_list(items: list[str]) -> list[str]:
    return [s.strip() for s in items if s.strip()]


Phone = Annotated[str, AfterValidator(normalize_bd_phone)]
ShortItem = Annotated[str, StringConstraints(max_length=100)]
ItemList = Annotated[list[ShortItem], Field(max_length=30), AfterValidator(_clean_list)]


class ProfileFields(BaseModel):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = (
        None
    )
    date_of_birth: Annotated[date | None, AfterValidator(_past_date)] = None
    sex: Sex = Sex.UNDISCLOSED
    height_cm: Annotated[float, Field(ge=30, le=250)] | None = None
    weight_kg: Annotated[float, Field(ge=1, le=400)] | None = None
    district: Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] | None = None
    phone: Phone | None = None
    emergency_contact_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None
    ) = None
    emergency_contact_phone: Phone | None = None
    known_conditions: ItemList = []
    allergies: ItemList = []
    preferred_reply_script: ReplyScript = ReplyScript.MIRROR


class ProfileIn(ProfileFields):
    """Full replacement (PUT). `version` is the one the client last saw: 0 when creating."""

    model_config = ConfigDict(extra="forbid")

    id: uuid.UUID | None = None  # client-generated UUID v7 for an offline-created profile
    version: int = Field(ge=0)

    @field_validator("id")
    @classmethod
    def _v7(cls, value: uuid.UUID | None) -> uuid.UUID | None:
        if value is not None and value.version != 7:
            raise ValueError("id must be a UUID v7")
        return value


class ProfileOut(ProfileFields):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]  # pydantic's documented pattern
    @property
    def age_years(self) -> int | None:
        return age_years(self.date_of_birth, _today_dhaka())

    @computed_field  # type: ignore[prop-decorator]
    @property
    def bmi(self) -> float | None:
        return bmi(self.height_cm, self.weight_kg)
