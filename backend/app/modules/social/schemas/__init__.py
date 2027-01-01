"""Request and response shapes for follow, feed, posts and offers consent (Sprint 29)."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

FollowKind = Literal["shop", "device_model", "category"]
PostKind = Literal["update", "offer"]
ReportReason = Literal["spam", "scam", "offensive", "not_true", "other"]
OfferChannel = Literal["whatsapp", "sms"]


class FollowOut(BaseModel):
    kind: FollowKind
    target_id: UUID
    name: str
    slug: str | None = None
    promos_muted: bool
    created_at: datetime


class FollowList(BaseModel):
    items: list[FollowOut]
    limit: int


class MuteIn(BaseModel):
    promos_muted: bool


class PostPhotoOut(BaseModel):
    id: UUID
    variants: dict[str, dict[str, object]]


class PostShopOut(BaseModel):
    id: UUID
    name: str
    slug: str
    verification_tier: str


class PostOut(BaseModel):
    id: UUID
    kind: PostKind
    body: str
    lang: str
    category_id: UUID | None = None
    category_name: str | None = None
    device_model_id: UUID | None = None
    model_name: str | None = None
    photos: list[PostPhotoOut]
    published_at: datetime
    shop: PostShopOut


class FeedItemOut(BaseModel):
    """One thing from something you follow. `type` says which of the two fields is set."""

    type: Literal["post", "listing"]
    id: UUID
    published_at: datetime
    post: PostOut | None = None
    title: str | None = None
    price: int | None = None
    currency: str | None = None
    shop: PostShopOut
    photos: list[PostPhotoOut]


class FeedPage(BaseModel):
    items: list[FeedItemOut]
    next_cursor: str | None = None
    following: int


class PostReportIn(BaseModel):
    reason: ReportReason


class PublicPosts(BaseModel):
    shop_id: UUID
    followers: int
    items: list[PostOut]


class PostIn(BaseModel):
    kind: PostKind
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=800)]
    lang: Literal["rw", "en", "fr"] = "rw"
    category_id: UUID | None = None
    device_model_id: UUID | None = None
    photo_ids: list[UUID] = Field(default_factory=list, max_length=4)


class PromotionOut(BaseModel):
    audience: int
    queued: int
    skipped: int
    finished: bool
    created_at: datetime


class ShopPostOut(BaseModel):
    post: PostOut
    status: Literal["published", "hidden"]
    hidden_reason: str | None = None
    promotion: PromotionOut | None = None


class ShopPostList(BaseModel):
    items: list[ShopPostOut]
    followers: int
    can_post: bool
    next_cursor: str | None = None


class PromotionPreview(BaseModel):
    audience: int
    followers: int
    can_send: bool
    blocker: (
        Literal["sends_disabled", "not_an_offer", "already_promoted", "too_soon", "no_audience"]
        | None
    ) = None
    next_allowed_at: datetime | None = None


class ModerationPostOut(BaseModel):
    post: PostOut
    status: str
    reasons: list[str]
    hidden_reason: str | None = None


class PostModerationIn(BaseModel):
    action: Literal["hide", "restore", "dismiss"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] | None = None


class ConsentChannelOut(BaseModel):
    channel: OfferChannel
    granted: bool
    night_allowed: bool
    granted_at: datetime | None = None


class ConsentRecordOut(BaseModel):
    channel: OfferChannel
    night_allowed: bool
    wording_version: int
    wording_lang: str
    source: str
    granted_at: datetime
    revoked_at: datetime | None = None
    revoke_source: str | None = None


class MarketingConsentOut(BaseModel):
    version: int
    lang: str
    text: str
    night_text: str
    channels: list[ConsentChannelOut]
    history: list[ConsentRecordOut]
    phone_available: bool
    offers_enabled: bool


class MarketingConsentIn(BaseModel):
    channels: list[OfferChannel] = Field(max_length=2)
    night_allowed: bool = False
    version: int
    lang: Literal["rw", "en", "fr"]
