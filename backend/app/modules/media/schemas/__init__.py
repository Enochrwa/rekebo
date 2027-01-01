from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Purpose = Literal[
    "shop_logo",
    "shop_cover",
    "shop_photo",
    "request_photo",
    "evidence",
    "listing_photo",
    "post_photo",
]
ContentType = Literal["image/jpeg", "image/png", "image/webp"]


class CreateMediaIn(BaseModel):
    purpose: Purpose
    content_type: ContentType
    size_bytes: int = Field(gt=0, le=64 * 1024 * 1024, description="Exact size of the file")


class UploadTarget(BaseModel):
    method: Literal["PUT"]
    url: str
    headers: dict[str, str]


class CreateMediaOut(BaseModel):
    id: UUID
    upload: UploadTarget
    expires_in: int
    max_bytes: int


class VariantOut(BaseModel):
    url: str
    width: int
    height: int


class MediaOut(BaseModel):
    id: UUID
    purpose: Purpose
    status: Literal["pending", "ready", "rejected"]
    width: int | None
    height: int | None
    variants: dict[str, VariantOut]
    reject_reason: str | None = None
