from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

ItemType = Literal["service", "product", "part", "device"]
Grade = Literal["new", "like_new", "good", "fair", "for_parts"]
ItemLang = Literal["rw", "en", "fr", "sw"]
Freshness = Literal["fresh", "ok", "stale"]
MAX_PRICE = 1_000_000_000  # RWF; far above any shop price, below int overflow trouble


class CategoryOut(BaseModel):
    id: UUID
    slug: str
    kind: str
    name: str
    children: list[CategoryOut] = []


class CategoryRef(BaseModel):
    id: UUID
    slug: str
    name: str


class MediaRef(BaseModel):
    id: UUID
    variants: dict[str, dict[str, object]]


def _clean(value: str) -> str:
    return " ".join(value.split())


class _ItemFields(BaseModel):
    @field_validator("title", "description", check_fields=False)
    @classmethod
    def _tidy(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if any(ord(c) < 32 and c not in "\n\t" for c in v):
            raise ValueError("control characters are not allowed")
        return v.strip()


class ItemIn(_ItemFields):
    type: ItemType
    category_id: UUID
    title: str = Field(min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    lang: ItemLang | None = None
    price_min: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    price_max: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    grade: Grade | None = None
    stock: int | None = Field(default=None, ge=0, le=100_000)
    status: Literal["draft", "active"] = "active"
    photo_media_ids: list[UUID] = Field(default_factory=list, max_length=5)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=10)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return _clean(v)


class ItemPatch(_ItemFields):
    category_id: UUID | None = None
    title: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    lang: ItemLang | None = None
    price_min: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    price_max: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    grade: Grade | None = None
    stock: int | None = Field(default=None, ge=0, le=100_000)
    status: Literal["draft", "active", "hidden"] | None = None
    attributes: dict[str, str] | None = Field(default=None, max_length=10)

    @field_validator("title")
    @classmethod
    def _title(cls, v: str | None) -> str | None:
        return _clean(v) if v else v


class FromTemplateIn(BaseModel):
    template_id: UUID
    answers: dict[str, str] = Field(default_factory=dict, max_length=10)
    photo_media_ids: list[UUID] = Field(default_factory=list, max_length=5)
    price_min: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    price_max: int | None = Field(default=None, ge=0, le=MAX_PRICE)
    stock: int | None = Field(default=None, ge=0, le=100_000)
    lang: ItemLang | None = None
    status: Literal["draft", "active"] = "active"


class PhotosIn(BaseModel):
    media_ids: list[UUID] = Field(max_length=5)


class StockIn(BaseModel):
    stock: int | None = Field(ge=0, le=100_000)


class ItemOut(BaseModel):
    id: UUID
    business_id: UUID
    type: ItemType
    category: CategoryRef
    title: str
    description: str | None
    lang: str
    price_min: int | None
    price_max: int | None
    currency: str
    grade: str | None
    stock: int | None
    status: str
    last_confirmed_at: datetime
    freshness: Freshness
    photos: list[MediaRef]
    attributes: dict[str, str]
    template_id: UUID | None
    created_at: datetime
    updated_at: datetime


class ItemPage(BaseModel):
    items: list[ItemOut]
    next_cursor: str | None = None


class PublicItemOut(BaseModel):
    id: UUID
    type: ItemType
    category: CategoryRef
    title: str
    description: str | None
    lang: str
    price_min: int | None
    price_max: int | None
    currency: str
    grade: str | None
    in_stock: bool | None
    last_confirmed_at: datetime
    freshness: Freshness
    photos: list[MediaRef]


class PublicItemPage(BaseModel):
    items: list[PublicItemOut]
    next_cursor: str | None = None


class TemplateFieldOut(BaseModel):
    key: str
    kind: Literal["text", "select"]
    required: bool
    label: str
    options: list[str] = []


class TemplateOut(BaseModel):
    id: UUID
    slug: str
    category: CategoryRef
    type: ItemType
    grade: str | None
    title_pattern: str
    fields: list[TemplateFieldOut]
