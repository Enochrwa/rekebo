"""Field-agent payouts (Sprint 23, ADR-0042)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

UUIDType = PG_UUID(as_uuid=True)
TZ = DateTime(timezone=True)


def _fk(target: str, ondelete: str = "SET NULL") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


class AgentPayout(IdMixin, TimestampMixin, Base):
    __tablename__ = "agent_payouts"

    agent_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users"))
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    shops: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    reference: Mapped[str | None] = mapped_column(String(40))
    approved_by_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users"))
    approved_at: Mapped[datetime | None] = mapped_column(TZ)
    paid_by_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users"))
    paid_at: Mapped[datetime | None] = mapped_column(TZ)


class AgentEarning(IdMixin, TimestampMixin, Base):
    __tablename__ = "agent_earnings"

    agent_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users"))
    shop_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses", "RESTRICT"))
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(8), server_default="accrued")
    payout_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("agent_payouts", "RESTRICT"))
    accrued_at: Mapped[datetime] = mapped_column(TZ)
