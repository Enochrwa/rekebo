import re
from datetime import datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Lang = Literal["rw", "en", "fr", "sw"]
Role = Literal["owner", "manager", "technician", "cashier"]
InviteRole = Literal["manager", "technician", "cashier"]
_ACCENTS = re.compile(r"[\x00-\x1f\x7f]")


def _clean(v: str) -> str:
    return _ACCENTS.sub("", v).strip()


class HourIn(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    opens: time
    closes: time

    @model_validator(mode="after")
    def _ordered(self) -> "HourIn":
        if self.closes <= self.opens:
            raise ValueError("closes must be after opens")
        return self


class HourOut(BaseModel):
    weekday: int
    opens: str
    closes: str


class LocationIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class BusinessCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    slug: str = Field(min_length=3, max_length=32)
    lang: Lang = "rw"
    admin_area_id: UUID
    address_hint: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=600)
    location: LocationIn | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    whatsapp_phone: str | None = Field(default=None, max_length=32)
    category_ids: list[UUID] = Field(min_length=1, max_length=8)
    hours: list[HourIn] = Field(default_factory=list, max_length=42)
    logo_media_id: UUID | None = None
    cover_media_id: UUID | None = None
    photo_media_ids: list[UUID] = Field(default_factory=list, max_length=10)

    @field_validator("name", "address_hint", "description")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        return _clean(v) if v is not None else None


class BusinessUpdateIn(BaseModel):
    """Only the fields present in the request change. `slug` is immutable (printed on QR kits)."""

    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=2, max_length=80)
    lang: Lang | None = None
    admin_area_id: UUID | None = None
    address_hint: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=600)
    location: LocationIn | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    whatsapp_phone: str | None = Field(default=None, max_length=32)
    category_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=8)
    logo_media_id: UUID | None = None
    cover_media_id: UUID | None = None
    photo_media_ids: list[UUID] | None = Field(default=None, max_length=10)


class HoursReplaceIn(BaseModel):
    hours: list[HourIn] = Field(max_length=42)


class SlugCheckOut(BaseModel):
    slug: str
    available: bool
    reason: str | None = Field(
        default=None, description="slug.length|format|numeric|reserved|taken"
    )


class MediaRef(BaseModel):
    id: UUID
    variants: dict[str, dict[str, object]]


class CategoryRef(BaseModel):
    id: UUID
    slug: str
    name: str


class AreaRef(BaseModel):
    id: UUID
    name: str
    level: str
    parent_name: str | None = None


class PointOut(BaseModel):
    lat: float
    lng: float


class BusinessOut(BaseModel):
    id: UUID
    slug: str
    public_code: str
    name: str
    description: str | None
    lang: Lang
    area: AreaRef
    address_hint: str | None
    location: PointOut | None
    timezone: str
    contact_phone: str | None
    whatsapp_phone: str | None
    verification_tier: str
    status: str
    categories: list[CategoryRef]
    hours: list[HourOut]
    logo: MediaRef | None
    cover: MediaRef | None
    photos: list[MediaRef]
    my_role: Role | None = None
    slug_change_allowed: bool = Field(
        default=False, description="Owner only: one free address change is still available"
    )


class SitemapShopOut(BaseModel):
    slug: str
    updated_at: datetime


class SitemapPageOut(BaseModel):
    items: list[SitemapShopOut]
    next_after: str | None = None


class PublicBusinessOut(BaseModel):
    indexable: bool = False
    slug: str
    public_code: str
    name: str
    description: str | None
    lang: Lang
    area: AreaRef
    address_hint: str | None
    location: PointOut | None
    timezone: str
    contact_phone: str | None
    whatsapp_phone: str | None
    verification_tier: str
    categories: list[CategoryRef]
    hours: list[HourOut]
    logo: MediaRef | None
    cover: MediaRef | None
    photos: list[MediaRef]
    premium_subdomain: bool = False


class MyBusinessOut(BaseModel):
    id: UUID
    slug: str
    name: str
    role: Role
    verification_tier: str
    status: str
    logo: MediaRef | None


class MemberOut(BaseModel):
    user_id: UUID
    role: Role
    display_name: str | None
    phone_masked: str | None
    is_me: bool
    since: datetime


class RoleChangeIn(BaseModel):
    role: Role


class InvitationCreateIn(BaseModel):
    phone: str = Field(min_length=5, max_length=32)
    role: InviteRole


class InvitationOut(BaseModel):
    id: UUID
    business_id: UUID
    business_name: str | None = None
    business_slug: str | None = None
    phone_masked: str
    role: InviteRole
    expires_at: datetime
    created_at: datetime


class EntitlementsOut(BaseModel):
    plan_code: str
    capabilities: dict[str, object]
    usage: dict[str, int]


class SlugChangeIn(BaseModel):
    slug: str = Field(min_length=3, max_length=32)
