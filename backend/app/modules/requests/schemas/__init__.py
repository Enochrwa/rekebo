from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

Urgency = Literal["today", "this_week", "flexible"]
Channel = Literal["whatsapp", "sms"]


class FaultDeviceOut(BaseModel):
    id: UUID
    slug: str
    name: str
    group: str | None
    faults: list[str]


class GuestCodeIn(BaseModel):
    """Guests have their own endpoint so the sign-in contract stays unchanged."""

    phone: str = Field(min_length=5, max_length=32, examples=["0788 123 456"])
    channel: Channel = "whatsapp"


class GuestVerifyIn(BaseModel):
    phone: str = Field(min_length=5, max_length=32)
    code: str = Field(min_length=6, max_length=9)

    @field_validator("code")
    @classmethod
    def _digits(cls, v: str) -> str:
        return v.replace(" ", "").replace("-", "")


class GuestSessionOut(BaseModel):
    guest_token: str
    expires_in: int


class RequestCreateIn(BaseModel):
    category_id: UUID
    district_id: UUID
    description: str = Field(min_length=10, max_length=600)
    fault_code: str | None = Field(default=None, max_length=40)
    urgency: Urgency = "this_week"
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    share_phone: bool = Field(
        default=False, description="Let a shop that can help call or message this number"
    )
    notify_channels: list[Channel] = Field(
        default_factory=list, description="Explicit opt-in; empty means no messages are sent"
    )
    photo_media_ids: list[UUID] = Field(default_factory=list, max_length=3)
    accept_terms: bool

    @field_validator("description")
    @classmethod
    def _trim(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("request.description_short")
        return v

    @model_validator(mode="after")
    def _point(self) -> "RequestCreateIn":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("request.lat_lng_together")
        return self


class PhotoOut(BaseModel):
    id: UUID
    variants: dict[str, dict[str, object]]


class RequestShopOut(BaseModel):
    business_id: UUID
    name: str
    slug: str
    verification_tier: str
    status: str
    distance_m: int | None
    contact_phone: str | None
    whatsapp_phone: str | None


class RequestSummaryOut(BaseModel):
    id: UUID
    status: str
    category_name: str
    fault_code: str | None
    district_name: str
    urgency: str
    description: str
    recipient_count: int
    quote_count: int = 0
    approved_quote_id: UUID | None = None
    created_at: datetime
    expires_at: datetime


class RequestOut(RequestSummaryOut):
    track_token: str
    share_phone: bool
    photos: list[PhotoOut]
    shops: list[RequestShopOut]


class RequestPage(BaseModel):
    items: list[RequestSummaryOut]
    next_cursor: str | None = None


class ShopRequestSummaryOut(BaseModel):
    id: UUID
    request_status: str
    my_status: str
    category_name: str
    fault_code: str | None
    district_name: str
    urgency: str
    description: str
    photo_count: int
    distance_m: int | None
    created_at: datetime


class ShopRequestOut(ShopRequestSummaryOut):
    photos: list[PhotoOut]
    share_phone: bool
    customer_phone: str | None
    decline_reason: str | None


class ShopRequestPage(BaseModel):
    items: list[ShopRequestSummaryOut]
    next_cursor: str | None = None
    accepting: bool


class RespondIn(BaseModel):
    action: Literal["interested", "declined"]
    reason: Literal["busy", "no_parts", "not_my_service", "too_far", "other"] | None = None


class RequestSettingsIn(BaseModel):
    accepting: bool
