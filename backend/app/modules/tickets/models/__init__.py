"""Repair tickets (S6-01, S6-02, S6-04): one ticket per approved quote.

A ticket opens in the same transaction that approves a quote (`quote_approved`) and follows the
repair until the customer confirms collection. Its commercial terms are *copied* from the immutable
quote snapshot, never edited. Every status change is an append-only `ticket_events` row.

`customer_ref` is the RLS key for the customer side, exactly as on `requests` and `quotes`.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

# The order a repair normally follows. `collected` and `cancelled` are final.
TICKET_STATUSES = (
    "quote_approved",
    "received",
    "diagnosed",
    "parts_ordered",
    "repaired",
    "tested",
    "ready",
    "collected",
    "cancelled",
)
ACTIVE_STATUSES = TICKET_STATUSES[:7]
FINAL_STATUSES = ("collected", "cancelled")
COLLECTION_BASES = ("customer", "auto")
CANCEL_REASONS = (
    "customer_declined",
    "cannot_repair",
    "part_unavailable",
    "no_show",
    "other",
)
EVIDENCE_STAGES = ("received", "diagnosed", "parts", "repaired", "tested", "handover")
ACTOR_KINDS = ("shop", "customer", "system")
EVENT_KINDS = ("status", "handover", "assign")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Ticket(IdMixin, TimestampMixin, Base):
    __tablename__ = "tickets"
    __table_args__ = (
        CheckConstraint(_in("status", TICKET_STATUSES), name="status"),
        CheckConstraint(
            f"collection_basis IS NULL OR {_in('collection_basis', COLLECTION_BASES)}",
            name="collection_basis",
        ),
        CheckConstraint(
            f"cancel_reason IS NULL OR {_in('cancel_reason', CANCEL_REASONS)}",
            name="cancel_reason",
        ),
        CheckConstraint("lang IN ('rw','en','fr','sw')", name="lang"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency"),
        CheckConstraint("warranty_days BETWEEN 0 AND 730", name="warranty_range"),
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint(
            "(status = 'collected') = (collected_at IS NOT NULL AND collection_basis IS NOT NULL)",
            name="collected_fields",
        ),
        CheckConstraint(
            "(status = 'cancelled') = (cancelled_at IS NOT NULL AND cancel_reason IS NOT NULL)",
            name="cancelled_fields",
        ),
        Index("uq_tickets_public_code", "public_code", unique=True),
        Index("uq_tickets_quote", "quote_id", unique=True),
        Index("uq_tickets_snapshot", "snapshot_id", unique=True),
        Index("uq_tickets_request", "request_id", unique=True),
        Index("ix_tickets_business_status", "business_id", "status", "created_at"),
        Index("ix_tickets_customer", "customer_ref", "created_at"),
        Index(
            "ix_tickets_handover_sweep",
            "handed_over_at",
            postgresql_where=text("status = 'ready' AND handed_over_at IS NOT NULL"),
        ),
    )

    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("requests.id", ondelete="RESTRICT"), nullable=False
    )
    quote_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="RESTRICT"), nullable=False
    )
    snapshot_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("quote_snapshots.id", ondelete="RESTRICT"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(14), nullable=False, server_default="quote_approved")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    technician_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    # Terms copied from the approved snapshot. They never change.
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    warranty_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    walk_in: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    category_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    promised_ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handed_over_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    collection_basis: Mapped[str | None] = mapped_column(String(10))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(20))


class TicketEvent(IdMixin, Base):
    """Append-only history of a ticket: UPDATE/DELETE/TRUNCATE are revoked and trigger-guarded."""

    __tablename__ = "ticket_events"
    __table_args__ = (
        CheckConstraint(_in("actor_kind", ACTOR_KINDS), name="actor_kind"),
        CheckConstraint(_in("kind", EVENT_KINDS), name="kind"),
        CheckConstraint(_in("to_status", TICKET_STATUSES), name="to_status"),
        CheckConstraint("note IS NULL OR char_length(note) <= 200", name="note_length"),
        Index("ix_ticket_events_ticket", "ticket_id", "created_at", "id"),
    )

    ticket_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False, server_default="status")
    from_status: Mapped[str | None] = mapped_column(String(14))
    to_status: Mapped[str] = mapped_column(String(14), nullable=False)
    actor_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TicketMedia(IdMixin, Base):
    """An evidence photo attached to a stage. Removing one only marks it, so a dispute can still
    see what was attached; the customer never sees removed photos and they do not count towards
    the review gate."""

    __tablename__ = "ticket_media"
    __table_args__ = (
        CheckConstraint(_in("stage", EVIDENCE_STAGES), name="stage"),
        CheckConstraint("caption IS NULL OR char_length(caption) <= 120", name="caption_length"),
        Index("uq_ticket_media_pair", "ticket_id", "media_id", unique=True),
        Index("ix_ticket_media_ticket", "ticket_id", "created_at"),
    )

    ticket_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=False
    )
    stage: Mapped[str] = mapped_column(String(10), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(120))
    uploaded_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
