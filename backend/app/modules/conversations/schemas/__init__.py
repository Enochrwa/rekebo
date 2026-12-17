"""Conversation request and response bodies (Sprint 6B). Neither side's phone number appears."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.modules.conversations.models import MAX_BODY, MAX_PHOTOS

Side = Literal["customer", "shop"]
Via = Literal["app", "whatsapp", "sms"]


class ConversationStartIn(BaseModel):
    request_id: UUID
    business_id: UUID


class ShopConversationStartIn(BaseModel):
    request_id: UUID


class MessageIn(BaseModel):
    body: str | None = Field(default=None, max_length=MAX_BODY)
    quick_reply: str | None = Field(default=None, max_length=30)
    photo_media_ids: list[UUID] = Field(default_factory=list, max_length=MAX_PHOTOS)

    @model_validator(mode="after")
    def _something(self) -> "MessageIn":
        if not (self.body or "").strip() and not self.quick_reply and not self.photo_media_ids:
            raise ValueError("write a message, pick a quick reply or attach a photo")
        return self


class ReadIn(BaseModel):
    seq: int = Field(ge=0)


class MessagePhotoOut(BaseModel):
    id: UUID
    variants: dict[str, str]


class MessageOut(BaseModel):
    id: UUID
    seq: int
    sender: Side
    mine: bool
    body: str | None
    quick_reply: str | None
    via: Via
    photos: list[MessagePhotoOut]
    hidden: bool
    removed: bool  # erased by retention
    created_at: datetime


class MessagePage(BaseModel):
    items: list[MessageOut]
    next_cursor: str | None


class ConversationOut(BaseModel):
    id: UUID
    code: str
    request_id: UUID
    business_id: UUID
    item: str
    district_name: str
    title: str  # the other side: the shop's name, or a neutral label for the customer
    last_message: str | None
    last_sender: Side | None
    last_message_at: datetime | None
    unread: int
    needs_reply: bool
    can_write: bool
    closed_reason: str | None
    blocked_by_me: bool
    ticket_id: UUID | None


class ConversationPage(BaseModel):
    items: list[ConversationOut]
    next_cursor: str | None
    unread_total: int


class UnreadOut(BaseModel):
    unread: int
    threads: int


class SavedReplyIn(BaseModel):
    body: str = Field(min_length=2, max_length=200)


class SavedReplyOut(BaseModel):
    id: UUID
    body: str


class QuickReplyOut(BaseModel):
    key: str
    text: str


class QuickRepliesOut(BaseModel):
    built_in: list[QuickReplyOut]
    saved: list[SavedReplyOut]


class MessageReportIn(BaseModel):
    reason: Literal["abuse", "personal_data", "spam", "scam", "other"]
    note: str | None = Field(default=None, max_length=300)


class MessageReportOut(BaseModel):
    reported: bool = True


class ModerationMessageOut(BaseModel):
    id: UUID
    seq: int
    sender: Side
    body: str | None
    photos: list[MessagePhotoOut]
    hidden: bool
    reported: bool
    created_at: datetime


class ModerationThreadOut(BaseModel):
    conversation_id: UUID
    business_id: UUID
    shop_name: str
    messages: list[ModerationMessageOut]


class ChatPhotoIn(BaseModel):
    content_type: Literal["image/jpeg", "image/png", "image/webp"]
    size_bytes: int = Field(gt=0)


class ChatPhotoUploadOut(BaseModel):
    id: UUID
    method: Literal["PUT"]
    url: str
    headers: dict[str, str]
    max_bytes: int


class MessageReportItemOut(BaseModel):
    id: UUID
    message_id: UUID
    business_id: UUID
    reason: str
    note: str | None
    status: Literal["open", "actioned", "dismissed"]
    outcome: str | None
    created_at: datetime
    handled_at: datetime | None


class MessageReportPage(BaseModel):
    items: list[MessageReportItemOut]
    next_cursor: str | None
    open_count: int


class MessageResolveIn(BaseModel):
    action: Literal["dismiss", "hide_message"]
