"""Weekly shop value summary (S8-04). One row per shop per week, written once by the weekly job.

The numbers are plain counts and sums over the shop's own tickets and quotes. They are kept so
the shop can see past weeks, and so a message that said "14 customers, RWF 412,000" can always be
checked against what was stored. A customer is only ever a count, never a name or a phone.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class ShopWeeklySummary(IdMixin, TimestampMixin, Base):
    __tablename__ = "shop_weekly_summaries"
    __table_args__ = (
        Index("uq_shop_weekly_summaries_week", "business_id", "week_start", unique=True),
        Index("ix_shop_weekly_summaries_week", "week_start"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    metrics: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
