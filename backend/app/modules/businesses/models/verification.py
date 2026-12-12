"""Verification tiers, the review queue, premises checks, field onboarding and QR kits (S3)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

TIERS = ("none", "basic", "verified", "trusted")
REQUEST_STATUSES = ("pending", "needs_info", "approved", "rejected", "withdrawn")
OPEN_STATUSES = ("pending", "needs_info")
ONBOARDING_STATUSES = ("pending_claim", "claimed", "declined", "expired")
KIT_STATUSES = ("available", "assigned", "void")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class VerificationRequest(IdMixin, TimestampMixin, Base):
    """A shop asking for a higher tier, or the record of an agent's on-the-spot grant.

    `source='owner'` goes through the admin queue. `source='agent'` is already approved (the agent
    visited the premises) and carries `qa_state='pending'` until an admin spot-checks it."""

    __tablename__ = "verification_requests"
    __table_args__ = (
        CheckConstraint(_in("requested_tier", ("verified", "trusted")), name="requested_tier"),
        CheckConstraint(_in("status", REQUEST_STATUSES), name="status"),
        CheckConstraint("source IN ('owner','agent','admin')", name="source"),
        CheckConstraint(
            "qa_state IS NULL OR qa_state IN ('pending','confirmed','revoked')", name="qa_state"
        ),
        Index(
            "uq_verification_requests_one_open",
            "business_id",
            unique=True,
            postgresql_where=text("status IN ('pending','needs_info')"),
        ),
        Index("ix_verification_requests_queue", "status", "created_at"),
        Index("ix_verification_requests_business", "business_id", "created_at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    requested_tier: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="pending")
    source: Mapped[str] = mapped_column(String(6), nullable=False, server_default="owner")
    submitted_by_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    evidence_media_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    note: Mapped[str | None] = mapped_column(Text)
    premises_check_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(String(40))
    decision_note: Mapped[str | None] = mapped_column(Text)
    qa_state: Mapped[str | None] = mapped_column(String(10))
    qa_by_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    qa_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VerificationEvent(IdMixin, Base):
    """Append-only tier history (UPDATE/DELETE revoked from the app roles; a test proves it)."""

    __tablename__ = "verification_events"
    __table_args__ = (
        CheckConstraint(_in("to_tier", TIERS), name="to_tier"),
        CheckConstraint(_in("from_tier", TIERS), name="from_tier"),
        CheckConstraint(
            "kind IN ('auto_basic','granted','revoked','downgraded','qa_revoked')", name="kind"
        ),
        Index("ix_verification_events_business", "business_id", "at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    from_tier: Mapped[str] = mapped_column(String(10), nullable=False)
    to_tier: Mapped[str] = mapped_column(String(10), nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    by_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    by_role: Mapped[str] = mapped_column(String(10), nullable=False, server_default="system")
    request_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    reason_code: Mapped[str | None] = mapped_column(String(40))
    evidence_media_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PremisesCheck(IdMixin, TimestampMixin, Base):
    """What a field agent saw on site. `checklist` is {item_key: bool}; the required keys live in
    `service/field.py` so adding one is a code review, not a migration."""

    __tablename__ = "premises_checks"
    __table_args__ = (
        CheckConstraint("result IN ('pass','fail','follow_up')", name="result"),
        Index("ix_premises_checks_business", "business_id", "created_at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    agent_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    checklist: Mapped[dict[str, bool]] = mapped_column(JSONB, nullable=False)
    owner_consented: Mapped[bool] = mapped_column(Boolean, nullable=False)
    visit_lat: Mapped[float | None] = mapped_column(Float(53))
    visit_lng: Mapped[float | None] = mapped_column(Float(53))
    distance_m: Mapped[int | None] = mapped_column(Integer)
    photo_media_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    result: Mapped[str] = mapped_column(String(10), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class AgentOnboarding(IdMixin, TimestampMixin, Base):
    """A shop an agent created for an owner who has not signed in yet. The owner claims it with
    the phone number the agent entered (verified by OTP at sign-in): nobody is made an owner
    without proving they hold that number."""

    __tablename__ = "agent_onboardings"
    __table_args__ = (
        CheckConstraint(_in("status", ONBOARDING_STATUSES), name="status"),
        Index("uq_agent_onboardings_business", "business_id", unique=True),
        Index("ix_agent_onboardings_agent", "agent_user_id", "created_at"),
        Index("ix_agent_onboardings_phone", "owner_phone_e164"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    agent_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    owner_phone_e164: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(14), nullable=False, server_default="pending_claim")
    claim_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    claimed_by_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class QrKit(IdMixin, TimestampMixin, Base):
    """A printed QR stand. The code is on the sticker; scanning it resolves to the shop's page.
    Assigning a kit closes the owner's free slug-change window (ADR-0019)."""

    __tablename__ = "qr_kits"
    __table_args__ = (
        CheckConstraint(_in("status", KIT_STATUSES), name="status"),
        CheckConstraint("code ~ '^[0-9A-HJKMNP-TV-Z]{8}$'", name="code"),
        CheckConstraint(
            "(status = 'assigned') = (business_id IS NOT NULL)", name="assigned_has_business"
        ),
        Index("uq_qr_kits_code", "code", unique=True),
        Index("ix_qr_kits_business", "business_id"),
        Index("ix_qr_kits_status", "status", "created_at"),
    )

    code: Mapped[str] = mapped_column(String(8), nullable=False)
    batch: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="available")
    business_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="RESTRICT")
    )
    assigned_by_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
