from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

TicketStatus = Literal[
    "quote_approved",
    "received",
    "diagnosed",
    "parts_ordered",
    "repaired",
    "tested",
    "ready",
    "collected",
    "cancelled",
]
Stage = Literal["received", "diagnosed", "parts", "repaired", "tested", "handover"]
CancelReason = Literal["customer_declined", "cannot_repair", "part_unavailable", "no_show", "other"]


class ShopRef(BaseModel):
    id: UUID
    name: str
    slug: str


class WarrantyOut(BaseModel):
    days: int
    state: Literal["none", "pending", "active", "expired"]
    starts_at: datetime | None
    ends_at: datetime | None


class EventOut(BaseModel):
    id: UUID
    kind: Literal["status", "handover", "assign"]
    from_status: TicketStatus | None
    to_status: TicketStatus
    actor_kind: Literal["shop", "customer", "system"]
    note: str | None
    created_at: datetime


class VariantOut(BaseModel):
    url: str
    width: int
    height: int


class EvidenceOut(BaseModel):
    id: UUID
    stage: Stage
    caption: str | None
    created_at: datetime
    variants: dict[str, VariantOut]


class ReviewMini(BaseModel):
    id: UUID
    rating: int
    body: str | None
    reply_text: str | None
    created_at: datetime


class TicketSummaryOut(BaseModel):
    id: UUID
    public_code: str
    request_id: UUID
    status: TicketStatus
    item: str
    shop: ShopRef
    total_amount: int
    currency: str
    promised_ready_at: datetime
    overdue: bool
    evidence_count: int
    approved_at: datetime
    ready_at: datetime | None
    collected_at: datetime | None
    warranty: WarrantyOut
    etag: str


class TicketOut(TicketSummaryOut):
    deposit_waiting: bool = False  # a shop asked for money to be put on hold (S17)
    walk_in: bool
    received_at: datetime | None
    handed_over_at: datetime | None
    collection_basis: Literal["customer", "auto"] | None
    cancel_reason: CancelReason | None
    cancelled_at: datetime | None
    events: list[EventOut]
    evidence: list[EvidenceOut]
    next_steps: list[TicketStatus] = Field(
        default_factory=list, description="What the SHOP may move it to (empty for customers)"
    )
    can_confirm_collection: bool = False
    can_cancel: bool = False
    review: ReviewMini | None = None
    can_review: bool = False
    review_blocker: str | None = None
    technician_user_id: UUID | None = None


class TicketPage(BaseModel):
    items: list[TicketSummaryOut]
    next_cursor: str | None


class TransitionIn(BaseModel):
    to: TicketStatus
    note: str | None = Field(default=None, max_length=200)
    cancel_reason: CancelReason | None = None


class AssignIn(BaseModel):
    technician_user_id: UUID | None


class EvidenceIn(BaseModel):
    stage: Stage
    media_ids: list[UUID] = Field(min_length=1, max_length=8)
    caption: str | None = Field(default=None, max_length=120)


class PublicWarrantyOut(BaseModel):
    """What the QR code opens. Nothing about the customer."""

    public_code: str
    shop_name: str
    shop_slug: str
    item: str
    status: TicketStatus
    warranty: WarrantyOut
    covered_total: int
    currency: str
    # The device's Passport, once this repair is part of it (`/p/{code}`).
    passport_code: str | None = None


class DashboardOut(BaseModel):
    new_requests: int
    quotes_waiting: int
    active_repairs: int
    ready_for_collection: int
    overdue: int
    awaiting_confirmation: int
    unanswered_reviews: int
    unread_messages: int = 0
    by_status: dict[str, int]


class InsightsOut(BaseModel):
    """Insights v0 (S6-06): plain counts over a window, nothing predicted."""

    days: int
    quotes_sent: int
    quotes_approved: int
    approval_rate: float | None
    repairs_completed: int
    repairs_cancelled: int
    median_hours_to_ready: float | None
    on_time_rate: float | None
    average_rating: float | None
    reviews: int
    revenue_collected: int
    currency: str
    top_categories: list["CategoryCount"]


class CategoryCount(BaseModel):
    category_id: UUID
    name: str
    count: int


InsightsOut.model_rebuild()


class HomeRepairOut(BaseModel):
    ticket_id: UUID
    request_id: UUID
    item: str
    shop: ShopRef
    status: TicketStatus
    step: int = Field(description="1-based position of `status` on the normal repair path")
    steps: int = Field(description="Number of steps on the path; the last one is ready to collect")
    promised_ready_at: datetime
    overdue: bool


class HomeRequestOut(BaseModel):
    request_id: UUID
    item: str
    quote_count: int
    created_at: datetime


class HomeOut(BaseModel):
    """What needs the signed-in customer's attention: one repair and one request, plus totals."""

    repair: HomeRepairOut | None
    repairs_active: int
    request: HomeRequestOut | None
    requests_waiting: int
