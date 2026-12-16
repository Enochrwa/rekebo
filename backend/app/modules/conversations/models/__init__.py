"""Conversation tables (Sprint 6B, ADR-0024).

A thread belongs to one request and one shop. It is the same thread from the first question under a
quote to the warranty follow-up. Message bodies are personal data (C2): they live here and nowhere
else (never in the outbox, the notification log or application logs)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

SENDER_KINDS = ("customer", "shop")
VIAS = ("app", "whatsapp", "sms")
BLOCKERS = ("customer", "shop")
HIDE_REASONS = ("abuse", "personal_data", "spam", "scam", "other")
MAX_BODY = 1000
MAX_PHOTOS = 3


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _uuid() -> PG_UUID[UUID]:
    return PG_UUID(as_uuid=True)


class Conversation(IdMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("lang IN ('rw','en','fr','sw')", name="lang"),
        CheckConstraint(
            "last_sender IS NULL OR " + _in("last_sender", SENDER_KINDS), name="last_sender"
        ),
        Index("uq_conversations_pair", "request_id", "business_id", unique=True),
        Index("uq_conversations_code", "code", unique=True),
        Index("ix_conversations_business", "business_id", "last_message_at"),
        Index("ix_conversations_customer", "customer_ref", "last_message_at"),
    )

    business_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    request_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    # Short, unguessable thread reference printed in messages ("#K7QP2M9X").
    code: Mapped[str] = mapped_column(String(12), nullable=False)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    last_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_sender: Mapped[str | None] = mapped_column(String(8))
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    customer_read_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    shop_replied_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # Set while a report is open: the only thing that lets staff read the thread.
    reported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConversationMessage(IdMixin, Base):
    __tablename__ = "conversation_messages"
    __table_args__ = (
        CheckConstraint(_in("sender_kind", SENDER_KINDS), name="sender_kind"),
        CheckConstraint(_in("via", VIAS), name="via"),
        CheckConstraint(
            f"body IS NULL OR char_length(body) BETWEEN 1 AND {MAX_BODY}", name="body_length"
        ),
        CheckConstraint(f"cardinality(photo_media_ids) <= {MAX_PHOTOS}", name="photo_count"),
        CheckConstraint(
            "body IS NOT NULL OR cardinality(photo_media_ids) > 0 OR redacted_at IS NOT NULL",
            name="not_empty",
        ),
        CheckConstraint(
            "hidden_reason IS NULL OR " + _in("hidden_reason", HIDE_REASONS), name="hidden_reason"
        ),
        CheckConstraint("(hidden_at IS NULL) = (hidden_reason IS NULL)", name="hidden_pair"),
        Index("uq_conversation_messages_seq", "conversation_id", "seq", unique=True),
        Index(
            "uq_conversation_messages_provider",
            "provider_msg_id",
            unique=True,
            postgresql_where=text("provider_msg_id IS NOT NULL"),
        ),
        Index("ix_conversation_messages_sender", "sender_key", "created_at"),
        Index("ix_conversation_messages_created", "created_at"),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    sender_kind: Mapped[str] = mapped_column(String(8), nullable=False)
    sender_user_id: Mapped[UUID | None] = mapped_column(
        _uuid(), ForeignKey("users.id", ondelete="SET NULL")
    )
    # Pseudonymous rate-limit key: "u:<user>" or "g:<phone HMAC>".
    sender_key: Mapped[str] = mapped_column(String(80), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    quick_reply: Mapped[str | None] = mapped_column(String(30))
    via: Mapped[str] = mapped_column(String(8), nullable=False, server_default="app")
    provider_msg_id: Mapped[str | None] = mapped_column(String(200))
    photo_media_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(20))
    redacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConversationRead(IdMixin, TimestampMixin, Base):
    """How far one shop member has read one thread (the customer's mark is on the thread)."""

    __tablename__ = "conversation_reads"
    __table_args__ = (
        Index("uq_conversation_reads_member", "conversation_id", "user_id", unique=True),
    )

    conversation_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    last_read_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class ConversationBlock(IdMixin, TimestampMixin, Base):
    """A block holds between one shop and one customer, across all their threads."""

    __tablename__ = "conversation_blocks"
    __table_args__ = (
        CheckConstraint(_in("blocked_by", BLOCKERS), name="blocked_by"),
        Index(
            "uq_conversation_blocks_active",
            "business_id",
            "customer_ref",
            "blocked_by",
            unique=True,
            postgresql_where=text("lifted_at IS NULL"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    blocked_by: Mapped[str] = mapped_column(String(8), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        _uuid(), ForeignKey("users.id", ondelete="SET NULL")
    )
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SavedReply(IdMixin, TimestampMixin, Base):
    """A shop's own canned answers, next to the built-in quick replies."""

    __tablename__ = "conversation_saved_replies"
    __table_args__ = (
        CheckConstraint("char_length(body) BETWEEN 2 AND 200", name="body_length"),
        Index("ix_conversation_saved_replies_business", "business_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        _uuid(), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(String(200), nullable=False)


class InboundMessage(IdMixin, Base):
    """Every provider message we accepted, once. No text and no phone number, only a hash."""

    __tablename__ = "inbound_messages"
    __table_args__ = (
        Index("uq_inbound_messages_ref", "provider", "provider_msg_id", unique=True),
        Index("ix_inbound_messages_received", "received_at"),
        Index("ix_inbound_messages_phone", "phone_hash", "received_at"),
    )

    provider: Mapped[str] = mapped_column(String(10), nullable=False)
    provider_msg_id: Mapped[str] = mapped_column(String(200), nullable=False)
    phone_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False, server_default="received")
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
