"""Structured repair requests (S4-03, S4-04).

`customer_ref` is the RLS key for the customer side: `u:<user id>` for a signed-in person,
`g:<HMAC of phone>` for a guest who only proved ownership of a number. It carries no personal
data, so recipients can repeat it without copying the phone number."""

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
    LargeBinary,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

URGENCIES = ("today", "this_week", "flexible")
REQUEST_STATUSES = ("open", "matched", "unmatched", "approved", "cancelled", "expired")
RECIPIENT_STATUSES = ("notified", "viewed", "interested", "declined", "selected")
DECLINE_REASONS = ("busy", "no_parts", "not_my_service", "too_far", "other")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class ServiceRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "requests"
    __table_args__ = (
        CheckConstraint(_in("urgency", URGENCIES), name="urgency"),
        CheckConstraint(_in("status", REQUEST_STATUSES), name="status"),
        CheckConstraint("lang IN ('rw','en','fr','sw')", name="lang"),
        CheckConstraint("char_length(description) BETWEEN 10 AND 600", name="description_length"),
        CheckConstraint("cardinality(photo_media_ids) <= 3", name="photo_count"),
        CheckConstraint("(lat IS NULL) = (lng IS NULL)", name="lat_lng_together"),
        Index("uq_requests_public_code", "public_code", unique=True),
        Index("ix_requests_customer", "customer_ref", "created_at"),
        Index("ix_requests_open_expiry", "status", "expires_at"),
    )

    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    requester_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    # PII: nulled by retention. Shops see it only if the customer chose to share it.
    contact_phone: Mapped[str | None] = mapped_column(String(16))
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    fault_code: Mapped[str | None] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text, nullable=False)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    district_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("admin_areas.id", ondelete="RESTRICT"), nullable=False
    )
    lat: Mapped[float | None] = mapped_column(Float(53))
    lng: Mapped[float | None] = mapped_column(Float(53))
    urgency: Mapped[str] = mapped_column(String(12), nullable=False, server_default="this_week")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="open")
    share_phone: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    photo_media_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    recipient_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    terms_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Set when a shop opened the request for a walk-in customer (S5-05).
    created_by_business_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="SET NULL")
    )


class RequestRecipient(IdMixin, TimestampMixin, Base):
    __tablename__ = "request_recipients"
    __table_args__ = (
        CheckConstraint(_in("status", RECIPIENT_STATUSES), name="status"),
        CheckConstraint(
            f"decline_reason IS NULL OR {_in('decline_reason', DECLINE_REASONS)}",
            name="decline_reason",
        ),
        Index("uq_request_recipients_pair", "request_id", "business_id", unique=True),
        Index("ix_request_recipients_business", "business_id", "created_at"),
    )

    request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    rank: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    distance_m: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="notified")
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decline_reason: Mapped[str | None] = mapped_column(String(20))


class ShopRequestSettings(IdMixin, TimestampMixin, Base):
    """A shop can pause incoming requests (holiday, full bench). No row means accepting."""

    __tablename__ = "shop_request_settings"
    __table_args__ = (Index("uq_shop_request_settings_business", "business_id", unique=True),)

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    accepting: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class GuestSession(IdMixin, TimestampMixin, Base):
    """Short-lived proof that the holder verified a phone by OTP (api-design §2.4)."""

    __tablename__ = "guest_sessions"
    __table_args__ = (Index("uq_guest_sessions_token", "token_hash", unique=True),)

    token_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    phone_e164: Mapped[str] = mapped_column(String(16), nullable=False)
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
