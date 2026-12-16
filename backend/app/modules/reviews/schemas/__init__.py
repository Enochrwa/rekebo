from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

HideReason = Literal[
    "abuse", "not_a_customer", "personal_data", "spam", "false_information", "other"
]
ReportReason = Literal[
    "abuse", "false_information", "not_a_customer", "personal_data", "spam", "scam", "other"
]


class ReviewIn(BaseModel):
    ticket_id: UUID
    rating: int = Field(ge=1, le=5)
    body: str | None = Field(default=None, max_length=600)
    lang: Literal["rw", "en", "fr"] = "rw"

    @field_validator("body")
    @classmethod
    def _trim(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class ReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=400)

    @field_validator("text")
    @classmethod
    def _trim(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("review.reply_short")
        return v


class ReviewOut(BaseModel):
    """A review as the public sees it: never the customer's identity."""

    id: UUID
    ticket_id: UUID | None = None
    rating: int
    body: str | None
    lang: str
    created_at: datetime
    reply_text: str | None
    replied_at: datetime | None
    verified: bool = True
    status: Literal["published", "hidden"] = "published"
    hidden_reason: str | None = None


class RatingSummaryOut(BaseModel):
    count: int
    average: float | None
    histogram: dict[str, int]


class ReviewPage(BaseModel):
    summary: RatingSummaryOut
    items: list[ReviewOut]
    next_cursor: str | None


class ReportIn(BaseModel):
    subject_type: Literal["review", "business"]
    subject_id: UUID
    reason: ReportReason
    note: str | None = Field(default=None, max_length=300)


class ReportOut(BaseModel):
    id: UUID
    subject_type: Literal["review", "business", "message"]
    subject_id: UUID
    subject_business_id: UUID
    reason: ReportReason
    note: str | None
    status: Literal["open", "actioned", "dismissed"]
    outcome: str | None
    created_at: datetime
    handled_at: datetime | None


class ReportPage(BaseModel):
    items: list[ReportOut]
    next_cursor: str | None
    open_count: int


class ResolveIn(BaseModel):
    action: Literal["dismiss", "hide_review", "hide_message"]
    hide_reason: HideReason | None = None


class HideIn(BaseModel):
    reason: HideReason
