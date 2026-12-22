import re
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

Lang = Literal["rw", "en", "fr", "sw"]


class ConsentGrantIn(BaseModel):
    purpose: str = Field(min_length=1, max_length=40)
    version: int = Field(ge=1)
    granted: bool = True


RESEND_AFTER = 30  # seconds; returned with every accepted code request


class OtpRequestIn(BaseModel):
    phone: str = Field(min_length=5, max_length=32, examples=["0788 123 456"])
    channel: Literal["whatsapp", "sms"] = "whatsapp"
    purpose: Literal["login"] = "login"


class OtpRequestOut(BaseModel):
    status: Literal["accepted"] = "accepted"
    expires_in: int = Field(description="Seconds until the code expires")
    resend_after: int = Field(description="Seconds before another code may be requested")


class OtpVerifyIn(BaseModel):
    phone: str = Field(min_length=5, max_length=32)
    code: str = Field(min_length=6, max_length=9, examples=["123456"])
    device_label: str | None = Field(default=None, max_length=80, examples=["Tecno Spark 10"])
    consents: list[ConsentGrantIn] = Field(default_factory=list, max_length=20)
    age_confirmed: bool = False

    @field_validator("code")
    @classmethod
    def _six_digits(cls, v: str) -> str:
        digits = re.sub(r"[\s-]", "", v)
        if not re.fullmatch(r"\d{6}", digits):
            raise ValueError("otp.format")
        return digits


class RefreshIn(BaseModel):
    """Mobile sends the token in the body; web relies on the httpOnly cookie (+ CSRF header)."""

    refresh_token: str | None = Field(default=None, max_length=200)


class IdentifierOut(BaseModel):
    kind: str
    masked: str
    verified: bool
    primary: bool


class PendingConsentOut(BaseModel):
    purpose: str
    version: int


class MeOut(BaseModel):
    id: UUID
    display_name: str | None
    lang: Lang
    country_code: str
    status: str
    identifiers: list[IdentifierOut]
    roles: list[str] = Field(description="Platform roles (agent/moderator/admin)")
    pending_consents: list[PendingConsentOut] = Field(
        description="Required consents the user must (re-)accept before continuing"
    )


class MeUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, max_length=80)
    lang: Lang | None = None


class AuthTokensOut(BaseModel):
    access_token: str
    token_type: Literal["Bearer"] = "Bearer"  # noqa: S105 (OAuth token type, not a secret)
    expires_in: int
    session_id: UUID
    refresh_token: str | None = Field(
        default=None, description="Omitted for web clients: the refresh token is an httpOnly cookie"
    )
    csrf_token: str | None = Field(
        default=None, description="Web only: echo in X-CSRF-Token on refresh/logout"
    )
    is_new_user: bool = False
    user: MeOut


class SessionOut(BaseModel):
    id: UUID
    device_label: str | None
    client: str | None
    created_at: datetime
    last_seen_at: datetime
    current: bool


class ConsentStatusOut(BaseModel):
    purpose: str
    required: bool
    current_version: int
    granted: bool
    granted_version: int | None
    granted_at: datetime | None
    up_to_date: bool


class ConsentsUpdateIn(BaseModel):
    items: list[ConsentGrantIn] = Field(min_length=1, max_length=20)


class ConsentPurposeOut(BaseModel):
    purpose: str
    version: int
    required: bool
    effective_from: datetime


class RevokedOut(BaseModel):
    revoked: int


class CsrfOut(BaseModel):
    csrf_token: str | None


# --- Second factor (S11-02) -----------------------------------------------------------------


class MfaStatusOut(BaseModel):
    enrolled: bool
    required: bool = Field(description="True for platform staff while enforcement is on")
    verified: bool = Field(description="This device has proven its factor within the window")
    recovery_codes_left: int
    locked_until: datetime | None = None


class MfaEnrolmentOut(BaseModel):
    secret: str = Field(description="Base32 key to type into an authenticator app")
    otpauth_uri: str = Field(description="Same key as an otpauth:// link (shown as a QR code)")


class MfaCodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=6, max_length=9, examples=["123456"])

    @field_validator("code")
    @classmethod
    def _digits(cls, v: str) -> str:
        v = v.replace(" ", "").strip()
        if not (len(v) == 6 and v.isdigit()):
            raise ValueError("code must be 6 digits")
        return v


class MfaVerifyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str | None = Field(default=None, max_length=9)
    recovery_code: str | None = Field(default=None, max_length=24)

    @field_validator("code")
    @classmethod
    def _digits(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.replace(" ", "").strip()
        if not (len(v) == 6 and v.isdigit()):
            raise ValueError("code must be 6 digits")
        return v


class MfaRecoveryCodesOut(BaseModel):
    recovery_codes: list[str] = Field(description="Shown once. Each works one time.")
    status: MfaStatusOut


class MfaVerifiedOut(BaseModel):
    status: MfaStatusOut
    recovery_codes_left: int | None = Field(
        default=None, description="Set when a recovery code was used to get in"
    )


class MfaResetIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=200)
