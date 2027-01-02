from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

Purpose = Literal[
    "shop_logo",
    "shop_cover",
    "shop_photo",
    "request_photo",
    "evidence",
    "listing_photo",
    "post_photo",
    "arrival_photo",
]
# Responses keep the values /v1 already promised (ADR-0015). A newer upload purpose is
# reported as the closest of them; the stored value does not change.
ReportedPurpose = Literal[
    "shop_logo",
    "shop_cover",
    "shop_photo",
    "request_photo",
    "evidence",
    "listing_photo",
]
_REPORTED_AS = {
    "post_photo": "shop_photo",
    "arrival_photo": "shop_photo",
    "story_photo": "shop_photo",
}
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
    purpose: ReportedPurpose
    status: Literal["pending", "ready", "rejected"]
    width: int | None
    height: int | None
    variants: dict[str, VariantOut]
    reject_reason: str | None = None

    @field_validator("purpose", mode="before")
    @classmethod
    def _keep_v1_values(cls, value: str) -> str:
        return _REPORTED_AS.get(value, value)
