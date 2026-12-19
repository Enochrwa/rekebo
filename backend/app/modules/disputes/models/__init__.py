"""Disputes and mediation (S8-03).

A dispute is about one repair ticket. It freezes an *evidence bundle* when it is opened (the
approved quote's hash, the ticket's history, the evidence photos by stage, the warranty terms) so
neither side can change the facts while the case runs. A human mediator reads it, asks questions,
proposes a settlement and, failing agreement, records a decision. Nothing here moves money:
Rekebo does not hold funds (ADR-0013), the outcome is a recorded, non-binding decision and it feeds
the dispute-rate gate (< 2 %).

States:  open -> in_mediation -> proposed -> resolved       (withdrawn from any open state)
`open` waits for the other side (3 days). When they answer, or the time is up, the case goes to
the mediation queue. The target is a decision within 7 days of opening.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

OPEN_STATUSES = ("open", "in_mediation", "proposed")
STATUSES = (*OPEN_STATUSES, "resolved", "withdrawn")
OPENED_BY = ("customer", "shop")
CUSTOMER_REASONS = (
    "not_repaired",
    "new_fault",
    "wrong_part",
    "price_differs",
    "warranty_refused",
    "late",
    "data_lost",
    "other",
)
SHOP_REASONS = ("not_collected", "refused_agreed_price", "false_claim", "abuse", "other")
REASONS = tuple(dict.fromkeys((*CUSTOMER_REASONS, *SHOP_REASONS)))
WANTED = ("redo", "refund", "partial_refund", "apology", "collect", "other")
OUTCOMES = ("agreed", "customer_favoured", "shop_favoured", "shared", "no_response", "withdrawn")
PROPOSAL_OUTCOMES = ("customer_favoured", "shop_favoured", "shared")
ESCALATIONS = ("responded", "no_response", "requested")
EVENT_KINDS = (
    "opened",
    "response",
    "message",
    "escalated",
    "assigned",
    "proposal",
    "accepted",
    "declined",
    "resolved",
    "withdrawn",
    "note",
)
ACTOR_KINDS = ("customer", "shop", "staff", "system")
VISIBILITIES = ("parties", "staff")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Dispute(IdMixin, TimestampMixin, Base):
    __tablename__ = "disputes"
    __table_args__ = (
        CheckConstraint(_in("status", STATUSES), name="status"),
        CheckConstraint(_in("opened_by", OPENED_BY), name="opened_by"),
        CheckConstraint(_in("reason", REASONS), name="reason"),
        CheckConstraint(_in("wanted", WANTED), name="wanted"),
        CheckConstraint(f"outcome IS NULL OR {_in('outcome', OUTCOMES)}", name="outcome"),
        CheckConstraint(
            f"escalated_reason IS NULL OR {_in('escalated_reason', ESCALATIONS)}",
            name="escalated_reason",
        ),
        CheckConstraint(
            f"proposal_outcome IS NULL OR {_in('proposal_outcome', PROPOSAL_OUTCOMES)}",
            name="proposal_outcome",
        ),
        CheckConstraint("char_length(description) BETWEEN 10 AND 800", name="description_length"),
        CheckConstraint(
            "(status IN ('resolved', 'withdrawn')) = "
            "(outcome IS NOT NULL AND resolved_at IS NOT NULL)",
            name="closed_fields",
        ),
        CheckConstraint("octet_length(bundle_sha256) = 32", name="bundle_hash"),
        Index("uq_disputes_public_code", "public_code", unique=True),
        Index(
            "uq_disputes_open_ticket",
            "ticket_id",
            unique=True,
            postgresql_where=text("status IN ('open', 'in_mediation', 'proposed')"),
        ),
        Index("ix_disputes_queue", "status", "due_at"),
        Index("ix_disputes_business", "business_id", "created_at"),
        Index("ix_disputes_customer", "customer_ref", "created_at"),
    )

    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    ticket_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    opened_by: Mapped[str] = mapped_column(String(8), nullable=False)
    opened_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(String(24), nullable=False)
    wanted: Mapped[str] = mapped_column(String(16), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="open")
    outcome: Mapped[str | None] = mapped_column(String(20))
    response_due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    escalated_reason: Mapped[str | None] = mapped_column(String(12))
    mediator_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    mediator_assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposal_outcome: Mapped[str | None] = mapped_column(String(20))
    proposal_note: Mapped[str | None] = mapped_column(Text)
    proposed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    customer_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    shop_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_note: Mapped[str | None] = mapped_column(Text)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bundle: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    bundle_sha256: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)


class DisputeEvent(IdMixin, Base):
    """The case file: what was said and done, in order. Staff-only notes are `visibility =
    'staff'` and neither party can read them."""

    __tablename__ = "dispute_events"
    __table_args__ = (
        CheckConstraint(_in("kind", EVENT_KINDS), name="kind"),
        CheckConstraint(_in("actor_kind", ACTOR_KINDS), name="actor_kind"),
        CheckConstraint(_in("visibility", VISIBILITIES), name="visibility"),
        CheckConstraint("body IS NULL OR char_length(body) <= 1000", name="body_length"),
        Index("ix_dispute_events_dispute", "dispute_id", "created_at"),
    )

    dispute_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("disputes.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    actor_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    visibility: Mapped[str] = mapped_column(String(8), nullable=False, server_default="parties")
    body: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
