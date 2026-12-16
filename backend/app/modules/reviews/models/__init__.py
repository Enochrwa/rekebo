"""Reviews and reports (S6-05).

A review exists only for a ticket the customer confirmed they collected AND that carries at least
one evidence photo (PRD §5.3); the service enforces that, the database enforces one review per
ticket and freezes what the customer wrote. Shops may reply, never delete. Moderators can hide a
review, which keeps the row (for appeals and audit) and removes it from every public count.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

REVIEW_STATUSES = ("published", "hidden")
HIDE_REASONS = ("abuse", "not_a_customer", "personal_data", "spam", "false_information", "other")
REPORT_SUBJECTS = ("review", "business", "message")
REPORT_REASONS = (
    "abuse",
    "false_information",
    "not_a_customer",
    "personal_data",
    "spam",
    "scam",
    "other",
)
REPORT_STATUSES = ("open", "actioned", "dismissed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Review(IdMixin, TimestampMixin, Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),
        CheckConstraint(_in("status", REVIEW_STATUSES), name="status"),
        CheckConstraint(
            f"hidden_reason IS NULL OR {_in('hidden_reason', HIDE_REASONS)}", name="hidden_reason"
        ),
        CheckConstraint("body IS NULL OR char_length(body) <= 600", name="body_length"),
        CheckConstraint(
            "reply_text IS NULL OR char_length(reply_text) BETWEEN 2 AND 400", name="reply_length"
        ),
        CheckConstraint("lang IN ('rw','en','fr','sw')", name="lang"),
        CheckConstraint("(reply_text IS NULL) = (replied_at IS NULL)", name="reply_pair"),
        CheckConstraint("(status = 'hidden') = (hidden_at IS NOT NULL)", name="hidden_pair"),
        Index("uq_reviews_ticket", "ticket_id", unique=True),
        Index("ix_reviews_business", "business_id", "status", "created_at"),
        Index("ix_reviews_customer", "customer_ref", "created_at"),
    )

    ticket_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("tickets.id", ondelete="RESTRICT"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="published")
    hidden_reason: Mapped[str | None] = mapped_column(String(20))
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reply_text: Mapped[str | None] = mapped_column(Text)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replied_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )


class Report(IdMixin, TimestampMixin, Base):
    """A person reports a review, a shop or a chat message. Only the reporter and platform staff can
    read it: the reported party is never told who reported it. A guest has no account, so a message
    report from a guest carries the pseudonymous customer reference instead."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint(_in("subject_type", REPORT_SUBJECTS), name="subject_type"),
        CheckConstraint(_in("reason", REPORT_REASONS), name="reason"),
        CheckConstraint(_in("status", REPORT_STATUSES), name="status"),
        CheckConstraint("note IS NULL OR char_length(note) <= 300", name="note_length"),
        CheckConstraint("num_nonnulls(reporter_user_id, reporter_ref) = 1", name="one_reporter"),
        Index("uq_reports_once", "reporter_user_id", "subject_type", "subject_id", unique=True),
        Index(
            "uq_reports_once_guest",
            "reporter_ref",
            "subject_type",
            "subject_id",
            unique=True,
            postgresql_where=text("reporter_ref IS NOT NULL"),
        ),
        Index("ix_reports_queue", "status", "created_at"),
        Index("ix_reports_business", "subject_business_id", "created_at"),
    )

    subject_type: Mapped[str] = mapped_column(String(10), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    # Not named `business_id` on purpose: this is not tenant data (see test_schema_guards).
    subject_business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    reporter_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    reporter_ref: Mapped[str | None] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="open")
    outcome: Mapped[str | None] = mapped_column(String(30))
    handled_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
