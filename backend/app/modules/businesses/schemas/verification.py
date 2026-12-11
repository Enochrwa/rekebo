from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.businesses.schemas import BusinessCreateIn

Tier = Literal["none", "basic", "verified", "trusted"]
RejectReason = Literal[
    "id_unreadable", "id_mismatch", "premises_not_shown", "duplicate", "incomplete", "other"
]


class VerificationRequestIn(BaseModel):
    evidence_media_ids: list[UUID] = Field(min_length=2, max_length=10)
    note: str | None = Field(default=None, max_length=500)


class EvidenceIn(BaseModel):
    media_ids: list[UUID] = Field(min_length=1, max_length=10)


class VerificationRequestOut(BaseModel):
    id: UUID
    requested_tier: str
    status: str
    source: str
    created_at: datetime
    evidence_count: int
    decision_reason: str | None
    decision_note: str | None
    qa_state: str | None


class VerificationEventOut(BaseModel):
    id: UUID
    from_tier: str
    to_tier: str
    kind: str
    by_role: str
    reason_code: str | None
    at: datetime


class VerificationStatusOut(BaseModel):
    tier: Tier
    tier_since: datetime | None
    open_request: VerificationRequestOut | None
    requests: list[VerificationRequestOut]
    events: list[VerificationEventOut]


class QueueItemOut(BaseModel):
    id: UUID
    business_id: UUID
    business_name: str
    business_slug: str
    current_tier: str
    requested_tier: str
    status: str
    source: str
    created_at: datetime
    evidence_count: int
    qa_state: str | None


class QueuePage(BaseModel):
    items: list[QueueItemOut]
    next_cursor: str | None = None


class EvidenceFileOut(BaseModel):
    id: UUID
    purpose: str
    variants: dict[str, dict[str, object]]


class PremisesCheckOut(BaseModel):
    id: UUID
    agent_user_id: UUID
    checklist: dict[str, bool]
    owner_consented: bool
    distance_m: int | None
    photo_count: int
    result: str
    notes: str | None
    created_at: datetime


class BusinessBrief(BaseModel):
    id: UUID
    name: str
    slug: str
    tier: str
    status: str
    contact_phone: str | None
    address_hint: str | None
    lat: float | None
    lng: float | None


class RequestDetailOut(BaseModel):
    request: VerificationRequestOut
    business: BusinessBrief
    evidence: list[EvidenceFileOut]
    premises_check: PremisesCheckOut | None
    events: list[VerificationEventOut]


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject", "needs_info"]
    identity_checked: bool = False
    premises_checked: bool = False
    reason: RejectReason | None = None
    note: str | None = Field(default=None, max_length=500)


class TierChangeIn(BaseModel):
    tier: Tier
    reason: str = Field(min_length=3, max_length=40, pattern=r"^[a-z0-9_]+$")


class QaIn(BaseModel):
    confirm: bool
    reason: str | None = Field(default=None, max_length=40, pattern=r"^[a-z0-9_]*$")


# ---- field agent ----
class AgentOnboardIn(BaseModel):
    business: BusinessCreateIn
    owner_phone: str = Field(min_length=8, max_length=32)


class AgentBusinessOut(BaseModel):
    business_id: UUID
    name: str
    slug: str
    tier: str
    status: str
    claim_status: str
    claim_expires_at: datetime
    owner_phone_masked: str
    created_at: datetime


class OnboardedOut(BaseModel):
    business_id: UUID
    slug: str
    claim_expires_at: datetime


class PremisesCheckIn(BaseModel):
    checklist: dict[str, bool]
    owner_consented: bool
    visit_lat: float = Field(ge=-90, le=90)
    visit_lng: float = Field(ge=-180, le=180)
    photo_media_ids: list[UUID] = Field(default_factory=list, max_length=12)
    result: Literal["pass", "fail", "follow_up"] = "pass"
    notes: str | None = Field(default=None, max_length=500)


class PremisesResultOut(BaseModel):
    id: UUID
    result: str
    verified: bool
    distance_m: int | None


class ClaimOut(BaseModel):
    id: UUID
    business_id: UUID
    business_name: str
    business_slug: str
    expires_at: datetime
    created_at: datetime


class KitBatchIn(BaseModel):
    count: int = Field(ge=1, le=200)
    batch: str | None = Field(default=None, max_length=40)


class KitOut(BaseModel):
    id: UUID
    code: str
    batch: str | None
    status: str
    business_id: UUID | None
    assigned_at: datetime | None
    created_at: datetime


class KitPage(BaseModel):
    items: list[KitOut]
    next_cursor: str | None = None


class AssignKitIn(BaseModel):
    code: str = Field(min_length=8, max_length=8)


class QrResolveOut(BaseModel):
    slug: str
