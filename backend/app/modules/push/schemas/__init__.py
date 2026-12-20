from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PushTokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=10, max_length=255)
    platform: Literal["android", "ios"]
    app_version: str = Field(min_length=1, max_length=32)
    locale: Literal["rw", "en", "fr"]


class PushTokenOut(BaseModel):
    id: UUID
    platform: Literal["android", "ios"]
    locale: Literal["rw", "en", "fr"]
    created_at: datetime
    last_seen_at: datetime
