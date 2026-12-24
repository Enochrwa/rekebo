from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class PaymentIntent(IdMixin, TimestampMixin, Base):
    """One attempt to collect one invoice through a payment provider."""

    __tablename__ = "payment_intents"

    business_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    reference: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    provider_ref: Mapped[str | None] = mapped_column(String(80))
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)  # asked for
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    received: Mapped[int | None] = mapped_column(BigInteger)  # actually collected
    fee: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="created")
    failure_code: Mapped[str | None] = mapped_column(String(30))
    review_reason: Mapped[str | None] = mapped_column(String(30))
    resolution: Mapped[str | None] = mapped_column(String(10))  # 'applied' | 'refunded'
    resolution_ref: Mapped[str | None] = mapped_column(String(40))
    resolved_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    phone_last4: Mapped[str] = mapped_column(String(4), nullable=False, server_default="")
    initiated_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checks: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class ProviderEventRecord(IdMixin, Base):
    """A verified callback, kept so a repeat is recognised. Normalised fields only."""

    __tablename__ = "payment_provider_events"

    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    event_id: Mapped[str] = mapped_column(String(100), nullable=False)
    reference: Mapped[str] = mapped_column(String(40), nullable=False)
    data: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(30))
