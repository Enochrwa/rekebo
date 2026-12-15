"""Honest Quote (S5-01, S5-02): quotes, their lines and the immutable approval snapshot.

A quote is a draft until the shop sends it. Once sent its content never changes (DB trigger);
changing the price means a *revision*, i.e. a new quote that supersedes the old one when sent.
Approval writes a `quote_snapshots` row that can never be updated or deleted (privileges AND a
trigger), carrying the attribution flag the commission rules need later (PRD §5.1).

`customer_ref` is the RLS key for the customer side, exactly as on `requests`.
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
    LargeBinary,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

QUOTE_STATUSES = (
    "draft",
    "sent",
    "approved",
    "declined",
    "not_chosen",
    "withdrawn",
    "expired",
    "superseded",
)
LINE_KINDS = ("labour", "part", "other")
# Ordered best to worst. The shop *declares* the grade; Truth Labels (S12) will say who vouched.
PART_GRADES = ("genuine", "oem", "aftermarket_a", "aftermarket_b", "refurbished", "used")
ATTRIBUTIONS = ("platform", "shop_owned")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Quote(IdMixin, TimestampMixin, Base):
    __tablename__ = "quotes"
    __table_args__ = (
        CheckConstraint(_in("status", QUOTE_STATUSES), name="status"),
        CheckConstraint("lang IN ('rw','en','fr','sw')", name="lang"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency"),
        CheckConstraint("total_amount BETWEEN 0 AND 50000000", name="total_range"),
        CheckConstraint("warranty_days BETWEEN 0 AND 730", name="warranty_range"),
        CheckConstraint("turnaround_hours BETWEEN 1 AND 720", name="turnaround_range"),
        CheckConstraint("valid_days BETWEEN 1 AND 14", name="valid_days_range"),
        CheckConstraint("note IS NULL OR char_length(note) <= 400", name="note_length"),
        CheckConstraint("revision >= 1", name="revision"),
        CheckConstraint(
            "content_hash IS NOT NULL OR status IN ('draft', 'withdrawn')", name="hash_when_sent"
        ),
        Index("uq_quotes_public_code", "public_code", unique=True),
        Index("ix_quotes_request", "request_id", "created_at"),
        Index("ix_quotes_business", "business_id", "created_at"),
        Index("ix_quotes_customer", "customer_ref", "created_at"),
        Index("ix_quotes_sent_expiry", "valid_until", postgresql_where=text("status = 'sent'")),
        # At most one working draft and one live (sent) quote per shop and request; a revision
        # therefore replaces the live quote only when it is sent.
        Index(
            "uq_quotes_one_draft",
            "request_id",
            "business_id",
            unique=True,
            postgresql_where=text("status = 'draft'"),
        ),
        Index(
            "uq_quotes_one_sent",
            "request_id",
            "business_id",
            unique=True,
            postgresql_where=text("status = 'sent'"),
        ),
        # Race-proof "one approved quote per request".
        Index(
            "uq_quotes_one_approved",
            "request_id",
            unique=True,
            postgresql_where=text("status = 'approved'"),
        ),
    )

    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("requests.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, server_default="draft")
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="1")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    warranty_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    turnaround_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_days: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="3")
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    walk_in: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    supersedes_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="SET NULL")
    )
    content_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Seconds from the request being created to this quote being sent: the "time to first
    # quote" metric (sprint 5 exit) is a plain SQL aggregate over this column.
    sent_after_seconds: Mapped[int | None] = mapped_column(Integer)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


class QuoteLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "quote_lines"
    __table_args__ = (
        CheckConstraint(_in("kind", LINE_KINDS), name="kind"),
        CheckConstraint(
            f"part_grade IS NULL OR {_in('part_grade', PART_GRADES)}", name="part_grade"
        ),
        CheckConstraint("(kind = 'part') = (part_grade IS NOT NULL)", name="grade_iff_part"),
        CheckConstraint("char_length(description) BETWEEN 3 AND 120", name="description_length"),
        CheckConstraint("quantity BETWEEN 1 AND 99", name="quantity_range"),
        CheckConstraint("unit_amount BETWEEN 0 AND 50000000", name="unit_range"),
        CheckConstraint("amount = quantity * unit_amount", name="amount_matches"),
        Index("ix_quote_lines_quote", "quote_id", "position"),
    )

    quote_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    description: Mapped[str] = mapped_column(String(120), nullable=False)
    part_grade: Mapped[str | None] = mapped_column(String(16))
    quantity: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    unit_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    catalog_item_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("catalog_items.id", ondelete="SET NULL")
    )


class QuoteSnapshot(IdMixin, Base):
    """What the customer approved, frozen. No UPDATE/DELETE privilege and a trigger that refuses
    both for every role. Holds no personal data: the shop is identified by id and name, the
    customer only by the opaque `approved_by_ref`."""

    __tablename__ = "quote_snapshots"
    __table_args__ = (
        CheckConstraint(_in("attribution", ATTRIBUTIONS), name="attribution"),
        Index("uq_quote_snapshots_quote", "quote_id", unique=True),
        Index("uq_quote_snapshots_request", "request_id", unique=True),
        Index("ix_quote_snapshots_business", "business_id", "approved_at"),
    )

    quote_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("quotes.id", ondelete="RESTRICT"), nullable=False
    )
    request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("requests.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False
    )
    attribution: Mapped[str] = mapped_column(String(12), nullable=False)
    attribution_basis: Mapped[str] = mapped_column(String(32), nullable=False)
    approved_by_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    body: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    sha256: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
