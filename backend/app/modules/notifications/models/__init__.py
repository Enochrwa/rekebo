"""Notification tables (S4-01, S4-06). No phone numbers and no message bodies are stored:
phones appear only as keyed hashes."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

CHANNELS = ("whatsapp", "sms")
LOG_STATUSES = ("queued", "held", "sent", "delivered", "read", "failed", "suppressed")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class NotificationPreference(IdMixin, TimestampMixin, Base):
    __tablename__ = "notification_prefs"
    __table_args__ = (
        CheckConstraint("quiet_start_min BETWEEN 0 AND 1439", name="quiet_start"),
        CheckConstraint("quiet_end_min BETWEEN 0 AND 1439", name="quiet_end"),
        Index("uq_notification_prefs_user", "user_id", unique=True),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    channel_order: Mapped[list[str]] = mapped_column(
        ARRAY(String(10)), nullable=False, server_default=text("'{whatsapp,sms}'")
    )
    # Minutes after local midnight (Africa/Kigali). Equal values switch quiet hours off.
    quiet_start_min: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default="1260"
    )
    quiet_end_min: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="420")
    topics_off: Mapped[list[str]] = mapped_column(
        ARRAY(String(30)), nullable=False, server_default=text("'{}'")
    )


class NotificationOptIn(IdMixin, TimestampMixin, Base):
    """Opt-in evidence per phone and channel (S4-06). Append-only: stopping sets `revoked_at`."""

    __tablename__ = "notification_opt_ins"
    __table_args__ = (
        CheckConstraint(_in("channel", CHANNELS), name="channel"),
        Index(
            "uq_notification_opt_ins_active",
            "phone_hash",
            "channel",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    phone_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_source: Mapped[str | None] = mapped_column(String(20))


class MarketingConsent(IdMixin, TimestampMixin, Base):
    """Permission to send promotions (S29-03). Separate from the transactional opt-ins above:
    agreeing to repair updates is not agreeing to offers. Each row is the proof of one grant: who,
    which channel, the exact wording shown, where it came from and when. A database trigger allows
    only one change to it, being revoked."""

    __tablename__ = "marketing_consents"
    __table_args__ = (
        CheckConstraint(_in("channel", CHANNELS), name="channel"),
        Index(
            "uq_marketing_consents_active",
            "user_id",
            "channel",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_marketing_consents_phone", "phone_hash"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    phone_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    channel: Mapped[str] = mapped_column(String(10), nullable=False)
    night_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    wording_version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    wording_lang: Mapped[str] = mapped_column(String(2), nullable=False)
    wording_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    ip_hash: Mapped[str | None] = mapped_column(String(64))
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_source: Mapped[str | None] = mapped_column(String(20))


class NotificationLog(IdMixin, TimestampMixin, Base):
    __tablename__ = "notification_log"
    __table_args__ = (
        CheckConstraint(_in("status", LOG_STATUSES), name="status"),
        Index("uq_notification_log_dedupe", "dedupe_key", unique=True),
        Index("ix_notification_log_provider_ref", "provider_ref"),
        Index("ix_notification_log_created", "created_at"),
        Index(
            "ix_notification_log_subject",
            "phone_hash",
            "created_at",
            postgresql_where=text("subject IS NOT NULL"),
        ),
    )

    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    phone_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    channel: Mapped[str | None] = mapped_column(String(10))
    template_key: Mapped[str] = mapped_column(String(60), nullable=False)
    lang: Mapped[str] = mapped_column(String(2), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(40))
    provider_ref: Mapped[str | None] = mapped_column(String(120))
    variables_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # What a reply to this message is about, e.g. "conv:<id>:shop". Ids only.
    subject: Mapped[str | None] = mapped_column(String(80))


class InAppNotification(IdMixin, TimestampMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("uq_notifications_dedupe", "dedupe_key", unique=True),
        Index("ix_notifications_user", "user_id", "id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    params: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WhatsappWindow(IdMixin, TimestampMixin, Base):
    """When a phone last wrote to our WhatsApp number: free-form replies are only allowed by the
    provider for 24 hours after that."""

    __tablename__ = "whatsapp_windows"
    __table_args__ = (Index("uq_whatsapp_windows_phone", "phone_hash", unique=True),)

    phone_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    last_inbound_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
