"""Commission terms a shop accepted, challenges to an attribution, and money given back (S18)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin


def _uuid(*, nullable: bool = False) -> Mapped[UUID]:
    return mapped_column(PG_UUID(as_uuid=True), nullable=nullable)


def _when(*, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=nullable)


class CommissionTerms(IdMixin, Base):
    __tablename__ = "commission_terms"

    business_id: Mapped[UUID] = _uuid()
    version: Mapped[str] = mapped_column(String(10), nullable=False)
    rate_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    accepted_by: Mapped[UUID | None] = _uuid(nullable=True)
    accepted_at: Mapped[datetime] = _when()


class CommissionReview(IdMixin, Base):
    """A shop saying "this was my own customer". One per repair."""

    __tablename__ = "commission_reviews"

    business_id: Mapped[UUID] = _uuid()
    ticket_id: Mapped[UUID] = _uuid()
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="open")
    opened_by: Mapped[UUID | None] = _uuid(nullable=True)
    created_at: Mapped[datetime] = _when()
    decided_by: Mapped[UUID | None] = _uuid(nullable=True)
    decided_at: Mapped[datetime | None] = _when(nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(300))


class CommissionRebate(IdMixin, Base):
    """Commission sent back to a shop by hand in the provider's dashboard, then recorded."""

    __tablename__ = "commission_rebates"

    business_id: Mapped[UUID] = _uuid()
    review_id: Mapped[UUID] = _uuid()
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    provider_ref: Mapped[str] = mapped_column(String(40), nullable=False)
    recorded_by: Mapped[UUID | None] = _uuid(nullable=True)
    created_at: Mapped[datetime] = _when()
