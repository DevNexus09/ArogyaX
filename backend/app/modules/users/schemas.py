import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.modules.users.models import Locale, UserRole, UserStatus


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: UserRole
    status: UserStatus
    locale: Locale
    full_name: str | None
    bmdc_reg_no: str | None
    email_verified_at: datetime | None
    created_at: datetime
