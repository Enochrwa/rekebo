"""Deposits held by the payment provider, the money movements around them, and reconciliation
(S17, ADR-0036)."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

MILESTONES = ("parts", "completion")
LIVE = ("requested", "held")


def _uuid(*, nullable: bool = False) -> Mapped[UUID]:
    return mapped_column(PG_UUID(as_uuid=True), nullable=nullable)


def _when(*, nullable: bool = True) -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=nullable)


class Deposit(IdMixin, TimestampMixin, Base):
    """What a shop asked a customer to put on hold for one milestone of one repair."""

    __tablename__ = "deposits"
    __table_args__ = (
        ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["ticket_id"], ["tickets.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="SET NULL"),
        ForeignKeyConstraint(["payee_user_id"], ["users.id"], ondelete="SET NULL"),
        ForeignKeyConstraint(["settled_dispute_id"], ["disputes.id"], ondelete="RESTRICT"),
        Index("ix_deposits_business", "business_id", "created_at"),
        Index("ix_deposits_ticket", "ticket_id", "created_at"),
        Index(
            "uq_deposits_live_milestone",
            "ticket_id",
            "milestone",
            unique=True,
            postgresql_where=text("status IN ('requested','held')"),
        ),
    )

    business_id: Mapped[UUID] = _uuid()
    ticket_id: Mapped[UUID] = _uuid()
    reference: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    customer_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    milestone: Mapped[str] = mapped_column(String(12), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    note: Mapped[str | None] = mapped_column(String(140))
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="requested")
    funded_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    released_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    refunded_amount: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    requested_by: Mapped[UUID | None] = _uuid(nullable=True)
    payee_user_id: Mapped[UUID | None] = _uuid(nullable=True)
    funded_at: Mapped[datetime | None] = _when()
    release_due_at: Mapped[datetime | None] = _when()
    stuck: Mapped[str | None] = mapped_column(String(30))  # a transfer failed: a person must act
    settled_dispute_id: Mapped[UUID | None] = _uuid(nullable=True)
    expires_at: Mapped[datetime] = _when(nullable=False)
    # S18: the terms the shop saw when it asked. Frozen by a database trigger.
    commission_bps: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    commission_basis: Mapped[str | None] = mapped_column(String(32))


class MoneyTransfer(IdMixin, TimestampMixin, Base):
    """One instruction to the provider: collect onto hold, release to the shop, or refund.
    A refund of an unapplied invoice payment (S16) has `intent_id` instead of `deposit_id`."""

    __tablename__ = "money_transfers"
    __table_args__ = (
        ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["deposit_id"], ["deposits.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["intent_id"], ["payment_intents.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["initiated_by"], ["users.id"], ondelete="SET NULL"),
        Index("ix_money_transfers_business", "business_id"),
        Index("ix_money_transfers_deposit", "deposit_id", "created_at"),
        Index(
            "ix_money_transfers_due",
            "next_check_at",
            postgresql_where=text("status IN ('created','pending')"),
        ),
        Index(
            "uq_money_transfers_open_collect",
            "deposit_id",
            unique=True,
            postgresql_where=text("kind = 'collect' AND status IN ('created','pending')"),
        ),
        Index(
            "uq_money_transfers_open_invoice_refund",
            "intent_id",
            unique=True,
            postgresql_where=text("status IN ('created','pending')"),
        ),
    )

    business_id: Mapped[UUID] = _uuid()
    deposit_id: Mapped[UUID | None] = _uuid(nullable=True)
    intent_id: Mapped[UUID | None] = _uuid(nullable=True)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    reason: Mapped[str] = mapped_column(String(12), nullable=False)
    reference: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(80))
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    received: Mapped[int | None] = mapped_column(BigInteger)
    fee: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    # S18: Rekebo's share of a release; the payee receives `amount - commission`.
    commission: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="created")
    failure_code: Mapped[str | None] = mapped_column(String(30))
    phone_last4: Mapped[str] = mapped_column(String(4), nullable=False, server_default="")
    initiated_by: Mapped[UUID | None] = _uuid(nullable=True)
    expires_at: Mapped[datetime] = _when(nullable=False)
    completed_at: Mapped[datetime | None] = _when()
    next_check_at: Mapped[datetime | None] = _when()
    checks: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")


class ReconciliationRun(IdMixin, Base):
    __tablename__ = "reconciliation_runs"
    __table_args__ = (ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),)

    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    period_from: Mapped[date] = mapped_column(Date, nullable=False)
    period_to: Mapped[date] = mapped_column(Date, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    matched: Mapped[int] = mapped_column(Integer, nullable=False)
    issues: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[UUID | None] = _uuid(nullable=True)
    created_at: Mapped[datetime] = _when(nullable=False)


class ReconciliationItem(IdMixin, Base):
    __tablename__ = "reconciliation_items"
    __table_args__ = (
        ForeignKeyConstraint(["run_id"], ["reconciliation_runs.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        Index("ix_reconciliation_items_run", "run_id"),
    )

    run_id: Mapped[UUID] = _uuid()
    reference: Mapped[str] = mapped_column(String(40), nullable=False)
    issue: Mapped[str] = mapped_column(String(24), nullable=False)
    ours: Mapped[int | None] = mapped_column(BigInteger)
    theirs: Mapped[int | None] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(String(200))
    resolved_by: Mapped[UUID | None] = _uuid(nullable=True)
    resolved_at: Mapped[datetime | None] = _when()
