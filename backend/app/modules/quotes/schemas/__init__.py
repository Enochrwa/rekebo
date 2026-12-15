from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

LineKind = Literal["labour", "part", "other"]
PartGrade = Literal["genuine", "oem", "aftermarket_a", "aftermarket_b", "refurbished", "used"]
QuoteStatus = Literal[
    "draft", "sent", "approved", "declined", "not_chosen", "withdrawn", "expired", "superseded"
]
Factor = Literal[
    "lowest_price", "best_parts", "fastest", "longest_warranty", "nearest", "most_trusted"
]
MAX_LINES = 12


class LineIn(BaseModel):
    kind: LineKind
    description: str = Field(min_length=3, max_length=120)
    part_grade: PartGrade | None = Field(
        default=None, description="Required for a part, forbidden otherwise"
    )
    quantity: int = Field(default=1, ge=1, le=99)
    unit_amount: int = Field(ge=0, le=50_000_000, description="Whole RWF, no decimals")
    catalog_item_id: UUID | None = None

    @field_validator("description")
    @classmethod
    def _trim(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 3:
            raise ValueError("quote.line_description_short")
        return v

    @model_validator(mode="after")
    def _grade(self) -> "LineIn":
        if (self.kind == "part") != (self.part_grade is not None):
            raise ValueError(
                "quote.part_grade_required" if self.kind == "part" else "quote.grade_on_non_part"
            )
        return self


class QuoteDraftIn(BaseModel):
    lines: list[LineIn] = Field(min_length=1, max_length=MAX_LINES)
    warranty_days: int = Field(ge=0, le=730, description="0 = no warranty, said plainly")
    turnaround_hours: int = Field(ge=1, le=720, description="Honest estimate of the repair time")
    valid_days: int = Field(default=3, ge=1, le=14)
    note: str | None = Field(default=None, max_length=400)

    @field_validator("note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class QuoteCreateIn(QuoteDraftIn):
    request_id: UUID


class LineOut(BaseModel):
    id: UUID
    position: int
    kind: LineKind
    description: str
    part_grade: PartGrade | None
    quantity: int
    unit_amount: int
    amount: int
    catalog_item_id: UUID | None


class QuoteSummaryOut(BaseModel):
    id: UUID
    request_id: UUID
    status: QuoteStatus
    revision: int
    currency: str
    total_amount: int
    warranty_days: int
    turnaround_hours: int
    valid_until: datetime | None
    walk_in: bool
    item: str = Field(description="Category name of the request, for list screens")
    district_name: str
    created_at: datetime
    sent_at: datetime | None


class ShopQuoteOut(QuoteSummaryOut):
    public_code: str
    valid_days: int
    note: str | None
    lines: list[LineOut]
    supersedes_id: UUID | None
    decided_at: datetime | None
    etag: str


class ShopQuotePage(BaseModel):
    items: list[QuoteSummaryOut]
    next_cursor: str | None = None


class QuoteShopOut(BaseModel):
    business_id: UUID
    name: str
    slug: str
    verification_tier: str
    distance_m: int | None
    contact_phone: str | None
    whatsapp_phone: str | None
    approved_quotes_12m: int = Field(
        description="Quotes customers approved in the last 12 months; not job completions"
    )


class PartQualityOut(BaseModel):
    grade: PartGrade
    rank: int = Field(description="1 (used) to 6 (genuine); the lowest grade among the parts")


class SnapshotOut(BaseModel):
    approved_at: datetime
    sha256: str


class CustomerQuoteOut(BaseModel):
    id: UUID
    request_id: UUID
    status: QuoteStatus
    shop: QuoteShopOut
    currency: str
    total_amount: int
    lines: list[LineOut]
    warranty_days: int
    turnaround_hours: int
    valid_until: datetime | None
    note: str | None
    sent_at: datetime | None
    etag: str = Field(description="Send back in If-Match when approving or declining")
    part_quality: PartQualityOut | None = Field(description="null when the quote has no parts")
    badges: list[Factor] = Field(description="Factors on which this quote is best (2+ quotes)")
    snapshot: SnapshotOut | None = None


class CompareOut(BaseModel):
    request_id: UUID
    request_status: str
    approved_quote_id: UUID | None
    quotes: list[CustomerQuoteOut]


class WalkInIn(QuoteDraftIn):
    customer_phone: str = Field(min_length=5, max_length=32, examples=["0788 123 456"])
    category_id: UUID
    district_id: UUID | None = Field(default=None, description="Defaults to the shop's district")
    description: str = Field(min_length=10, max_length=600)
    fault_code: str | None = Field(default=None, max_length=40)
    send: bool = Field(default=True, description="Send now, or keep as a draft to finish later")


class WalkInOut(BaseModel):
    request_id: UUID
    quote: ShopQuoteOut
    track_url: str | None = Field(
        description="Show as a QR code: the customer opens it on their own phone to approve"
    )


class QuoteSuggestionOut(BaseModel):
    catalog_item_id: UUID
    kind: LineKind
    description: str
    unit_amount: int | None
    price_max: int | None
    freshness: str


class QuoteMetricsOut(BaseModel):
    since: datetime
    matched_requests: int
    requests_with_quote: int
    quotes_sent: int
    median_first_quote_seconds: float | None
    p90_first_quote_seconds: float | None
    requests_with_three_or_more: int
    share_with_three_or_more: float | None
    by_status: dict[str, int]
    acceptance_rate: float | None
