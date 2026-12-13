from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Channel = Literal["whatsapp", "sms"]
DEFAULT_ORDER: tuple[Channel, ...] = ("whatsapp", "sms")


class NotificationOut(BaseModel):
    id: UUID
    kind: str
    params: dict[str, object]
    read: bool
    created_at: datetime


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    unread: int
    next_cursor: str | None = None


class PreferencesIn(BaseModel):
    opted_in: list[Channel] = Field(default_factory=list)
    channel_order: list[Channel] = Field(default_factory=lambda: list(DEFAULT_ORDER))
    quiet_start_min: int = Field(default=1260, ge=0, le=1439)
    quiet_end_min: int = Field(default=420, ge=0, le=1439)
    topics_off: list[str] = Field(default_factory=list, max_length=10)


class PreferencesOut(PreferencesIn):
    topics: list[str]


class StopIn(BaseModel):
    token: str = Field(min_length=10, max_length=140)


class DeadLetterOut(BaseModel):
    id: UUID
    topic: str
    attempts: int
    error: str
    failed_at: datetime
    replayed_at: datetime | None


class DeliveryStatOut(BaseModel):
    channel: str | None
    status: str
    count: int
