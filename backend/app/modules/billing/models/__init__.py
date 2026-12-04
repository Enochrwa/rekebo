from uuid import UUID

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, String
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
