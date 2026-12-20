from typing import Self

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.modules.auth.passwords import password_problem
from app.modules.users.models import Locale
from app.modules.users.schemas import UserOut


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)  # caps argon2 work on huge inputs
    locale: Locale = Locale.BN

    @model_validator(mode="after")
    def _check_password(self) -> Self:
        problem = password_problem(self.password, self.email)
        if problem:
            raise ValueError(problem)
        return self


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(max_length=2048)
    new_password: str = Field(max_length=256)


class VerifyEmailIn(BaseModel):
    token: str = Field(max_length=2048)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=256)
    device_label: str | None = Field(default=None, max_length=100)


class RefreshIn(BaseModel):
    refresh_token: str = Field(max_length=256)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"  # noqa: S105 — the OAuth scheme name, not a secret
    expires_in: int
    user: UserOut
