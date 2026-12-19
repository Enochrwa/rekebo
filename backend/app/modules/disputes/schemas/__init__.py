from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Status = Literal["open", "in_mediation", "proposed", "resolved", "withdrawn"]
Reason = Literal[
    "not_repaired",
    "new_fault",
    "wrong_part",
    "price_differs",
    "warranty_refused",
    "late",
    "data_lost",
    "not_collected",
    "refused_agreed_price",
    "false_claim",
    "abuse",
    "other",
]
Wanted = Literal["redo", "refund", "partial_refund", "apology", "collect", "other"]
Outcome = Literal[
    "agreed", "customer_favoured", "shop_favoured", "shared", "no_response", "withdrawn"
]
ProposalOutcome = Literal["customer_favoured", "shop_favoured", "shared"]
Side = Literal["customer", "shop"]


class OpenIn(BaseModel):
    reason: Reason
    wanted: Wanted
    description: str = Field(min_length=10, max_length=800)


class StatementIn(BaseModel):
    body: str = Field(min_length=2, max_length=1000)


class AnswerIn(BaseModel):
    accept: bool


class EventOut(BaseModel):
    id: UUID
    kind: str
    actor_kind: Literal["customer", "shop", "staff", "system"]
    mine: bool
    body: str | None
    data: dict[str, object]
    visibility: Literal["parties", "staff"]
    created_at: datetime


class EvidencePhoto(BaseModel):
    stage: str
    count: int


class BundleOut(BaseModel):
    sha256: str
    quote_sha256: str | None
    attribution: str | None
    total_amount: int
    currency: str
    warranty_days: int
    ticket_status: str
    ticket_code: str
    approved_at: datetime | None
    promised_ready_at: datetime | None
    ready_at: datetime | None
    collected_at: datetime | None
    collection_basis: str | None
    shop_name: str
    item: str
    timeline: list[dict[str, object]]
    evidence: list[EvidencePhoto]
    device_code: str | None
    review_rating: int | None


class DisputeSummaryOut(BaseModel):
    id: UUID
    public_code: str
    ticket_id: UUID
    status: Status
    outcome: Outcome | None
    opened_by: Side
    reason: Reason
    wanted: Wanted
    shop_name: str
    item: str
    created_at: datetime
    response_due_at: datetime
    due_at: datetime
    overdue: bool
    mediator_assigned: bool
    needs_my_answer: bool


class DisputeOut(DisputeSummaryOut):
    description: str
    responded_at: datetime | None
    escalated_reason: str | None
    proposal_outcome: ProposalOutcome | None
    proposal_note: str | None
    proposed_at: datetime | None
    customer_accepted_at: datetime | None
    shop_accepted_at: datetime | None
    resolution_note: str | None
    resolved_at: datetime | None
    bundle: BundleOut
    events: list[EventOut]
    can_respond: bool
    can_withdraw: bool
    can_message: bool
    can_answer_proposal: bool
    can_request_mediation: bool


class DisputePage(BaseModel):
    items: list[DisputeSummaryOut]
    next_cursor: str | None


class StaffDisputeOut(DisputeOut):
    mediator_is_me: bool
    customer_hint: str


class StaffNoteIn(BaseModel):
    body: str = Field(min_length=2, max_length=1000)
    to_parties: bool = False


class ProposeIn(BaseModel):
    outcome: ProposalOutcome
    note: str = Field(min_length=10, max_length=800)


class DecideIn(BaseModel):
    outcome: ProposalOutcome
    note: str = Field(min_length=10, max_length=800)


class DisputeStatsOut(BaseModel):
    opened: int
    open_now: int
    overdue: int
    resolved: int
    resolved_in_target: int
    median_resolution_hours: float | None
    outcomes: dict[str, int]
    rate_percent: float | None
    collected_jobs: int
