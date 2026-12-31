from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Plan(IdMixin, TimestampMixin, Base):
    """Plans are data (ADR-0013). Code checks capability keys, never plan names."""

    __tablename__ = "plans"
    __table_args__ = (
        CheckConstraint("interval IN ('month','year')", name="interval"),
        CheckConstraint("price >= 0", name="price"),
        Index("uq_plans_code", "code", unique=True),
    )

    code: Mapped[str] = mapped_column(String(40), nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0")
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    interval: Mapped[str] = mapped_column(String(8), nullable=False, server_default="month")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class PlanCapability(IdMixin, TimestampMixin, Base):
    """`value` is JSON: an int limit (`staff.members_max`), a bool flag, or null for 'unlimited'."""

    __tablename__ = "plan_capabilities"
    __table_args__ = (Index("uq_plan_capabilities_plan_cap", "plan_id", "capability", unique=True),)

    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plans.id", ondelete="CASCADE"), nullable=False
    )
    capability: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[object] = mapped_column(JSONB, nullable=True)


class BillingSettings(IdMixin, TimestampMixin, Base):
    """One row. Guarantee thresholds and where to pay: data, so no deploy to change them."""

    __tablename__ = "billing_settings"

    unlock_enquiries: Mapped[int] = mapped_column(Integer, nullable=False, server_default="3")
    monthly_guarantee: Mapped[int] = mapped_column(Integer, nullable=False, server_default="3")
    invoice_due_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    grace_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="7")
    momo_pay_code: Mapped[str] = mapped_column(String(20), nullable=False, server_default="")
    momo_account_name: Mapped[str] = mapped_column(String(80), nullable=False, server_default="")


class BillingAccount(IdMixin, TimestampMixin, Base):
    __tablename__ = "billing_accounts"
    __table_args__ = (
        ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        UniqueConstraint("business_id", name="uq_billing_accounts_business"),
    )

    business_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    proof_unlocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pilot_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Subscription(IdMixin, TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="RESTRICT"),
        UniqueConstraint("business_id", name="uq_subscriptions_business"),
    )

    business_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    plan_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )


class Invoice(IdMixin, TimestampMixin, Base):
    __tablename__ = "invoices"
    __table_args__ = (
        ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["decided_by"], ["users.id"], ondelete="SET NULL"),
        Index("ix_invoices_business", "business_id", "created_at"),
        Index(
            "uq_invoices_momo_txn",
            "momo_txn_id",
            unique=True,
            postgresql_where=text("status IN ('submitted','paid')"),
        ),
        Index(
            "uq_invoices_one_unpaid",
            "business_id",
            unique=True,
            postgresql_where=text("status IN ('open','submitted')"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    plan_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    reference: Mapped[str] = mapped_column(String(16), nullable=False, unique=True)
    months: Mapped[int] = mapped_column(Integer, nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="open")
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    momo_txn_id: Mapped[str | None] = mapped_column(String(40))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    reject_reason: Mapped[str | None] = mapped_column(String(20))


class ProofWindow(IdMixin, TimestampMixin, Base):
    """One paid month of the Rekebo Proof guarantee."""

    __tablename__ = "proof_windows"
    __table_args__ = (
        ForeignKeyConstraint(["business_id"], ["businesses.id"], ondelete="RESTRICT"),
        ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="RESTRICT"),
        Index("ix_proof_windows_due", "status", "ends_at"),
        UniqueConstraint("invoice_id", "starts_at", name="uq_proof_windows_invoice"),
    )

    business_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target: Mapped[int] = mapped_column(Integer, nullable=False)
    enquiries: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")
