from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

Condition = Literal["new", "refurbished", "used"]
Availability = Literal["upcoming", "in_stock", "sold_out"]
ReportReason = Literal["spam", "scam", "offensive", "not_true", "other"]
Lang = Literal["rw", "en", "fr"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=800)]
Size = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12)]
Price = Annotated[int, Field(gt=0, le=1_000_000_000, description="Whole Rwandan francs")]
Quantity = Annotated[int, Field(ge=0, le=10_000)]
PhotoIds = Annotated[list[UUID], Field(min_length=1, max_length=4)]
Sizes = Annotated[list[Size], Field(max_length=20)]


class ArrivalIn(BaseModel):
    category_id: UUID
    device_model_id: UUID | None = None
    title: Title
    description: Description = ""
    lang: Lang
    condition: Condition
    price: Price
    quantity: Quantity
    sizes: Sizes = []
    photo_ids: PhotoIds
    drops_at: datetime | None = Field(
        default=None, description="A future time makes this an upcoming drop"
    )


class ArrivalPatchIn(BaseModel):
    """Only the fields sent are changed."""

    title: Title | None = None
    description: Description | None = None
    condition: Condition | None = None
    price: Price | None = None
    quantity: Quantity | None = None
    sizes: Sizes | None = None
    photo_ids: PhotoIds | None = None
    drops_at: datetime | None = None


class ArrivalShopOut(BaseModel):
    id: UUID
    name: str
    slug: str
    verification_tier: str


class ArrivalPhotoOut(BaseModel):
    id: UUID
    variants: dict[str, dict[str, object]]


class ArrivalOut(BaseModel):
    id: UUID
    shop: ArrivalShopOut
    category_id: UUID
    category_name: str
    device_model_id: UUID | None
    device_model_name: str | None
    title: str
    description: str
    lang: str
    condition: Condition
    price: int
    previous_price: int | None = Field(description="Set only after a real price drop")
    currency: str
    # Stock is not shown before a drop goes on sale.
    quantity: int | None
    sizes: list[str]
    photos: list[ArrivalPhotoOut]
    availability: Availability
    released_at: datetime


class WatchedArrivalOut(ArrivalOut):
    saved: bool
    reminder: bool


class ArrivalPage(BaseModel):
    items: list[ArrivalOut]
    next_cursor: str | None = None


class ShopArrivalOut(BaseModel):
    arrival: ArrivalOut
    status: str
    hidden_reason: str | None = None
    # People waiting or who saved it, rounded up to 5 so a count cannot point at a person.
    saved: int
    reminders: int


class ShopArrivalPage(BaseModel):
    items: list[ShopArrivalOut]
    next_cursor: str | None = None
    can_post: bool


class WatchList(BaseModel):
    items: list[WatchedArrivalOut]


class PreferencesIO(BaseModel):
    follow_alerts: bool = Field(description="Tell me in the app about arrivals from what I follow")
    push_new: bool = Field(description="Also send those to my phone")
    upgrade_suggestions: bool = Field(description="Tell me when my device has a newer model")


class UpgradeOut(BaseModel):
    device_id: UUID
    device_name: str
    arrival: ArrivalOut


class UpgradeList(BaseModel):
    enabled: bool
    items: list[UpgradeOut]


class ArrivalReportIn(BaseModel):
    reason: ReportReason


class ModerationArrivalOut(BaseModel):
    arrival: ArrivalOut
    status: str
    reasons: list[str]
    hidden_reason: str | None = None


class ArrivalModerationIn(BaseModel):
    action: Literal["hide", "restore", "dismiss"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None
