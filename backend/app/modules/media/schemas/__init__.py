from typing import Literal, get_args
from uuid import UUID

from pydantic import BaseModel, Field

Purpose = Literal[
    "shop_logo", "shop_cover", "shop_photo", "item_photo", "request_photo", "evidence"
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
    # Responses may gain purposes over time (item_photo arrived in Sprint 3), so the value set is
    # declared extensible: a client must tolerate values it does not know (oasdiff-friendly).
    purpose: str = Field(json_schema_extra={"x-extensible-enum": list(get_args(Purpose))})
    status: Literal["pending", "ready", "rejected"]
    width: int | None
    height: int | None
    variants: dict[str, VariantOut]
    reject_reason: str | None = None
