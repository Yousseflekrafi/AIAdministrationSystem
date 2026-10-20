from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints, field_validator

from app.users.schemas import UserOut

Password = Annotated[str, Field(min_length=12, max_length=128)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: FullName
    password: Password

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=128)]

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class EmailRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class TokenRequest(BaseModel):
    token: Annotated[str, Field(min_length=16, max_length=256)]


class ResetPasswordRequest(TokenRequest):
    password: Password


class ChangePasswordRequest(BaseModel):
    current_password: Annotated[str, Field(min_length=1, max_length=128)]
    new_password: Password


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_at: datetime
    user: UserOut
    # Inactivity limit the browser enforces (and the server checks on refresh); 0 = none.
    idle_timeout_seconds: int = 0


class RefreshRequest(BaseModel):
    # Seconds since the person last used the app (not background polling). Absent =
    # unknown, which never counts as activity.
    idle_seconds: int | None = Field(default=None, ge=0, le=90 * 86400)


class SessionOut(BaseModel):
    id: str
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    ip_address: str | None
    user_agent: str | None
    current: bool


class MessageResponse(BaseModel):
    message: str


class TwoFactorRequiredResponse(BaseModel):
    """Password accepted; send an authenticator or recovery code to finish signing in."""

    two_factor_required: bool = True
    challenge: str


class TwoFactorLoginRequest(BaseModel):
    challenge: str = Field(min_length=10, max_length=2000)
    code: str = Field(min_length=6, max_length=32)


class TwoFactorCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class TwoFactorDisableRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=6, max_length=32)


class TwoFactorSetupOut(BaseModel):
    # Shown once, to scan or type into the authenticator app.
    secret: str
    otpauth_uri: str


class TwoFactorStatusOut(BaseModel):
    enabled: bool
    recovery_codes_left: int


class RecoveryCodesOut(BaseModel):
    codes: list[str]
