"""Parts Radar tables. Every row belongs to one shop (`business_id`); other shops never read
them directly: the search runs in the service, in the system context, after a membership check."""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.part_grades import PART_GRADES
from app.db.base import Base, IdMixin, TimestampMixin

SUPPLIER_STATUSES = ("pending", "approved", "rejected", "suspended")
PART_STATUSES = ("active", "archived")
REJECT_REASONS = ("incomplete", "not_a_parts_seller", "unreachable", "policy", "other")
REPORT_REASONS = ("out_of_stock", "wrong_price", "wrong_model", "no_answer")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, *, ondelete: str = "RESTRICT") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


UUIDType = PG_UUID(as_uuid=True)


class SupplierProfile(IdMixin, TimestampMixin, Base):
    __tablename__ = "supplier_profiles"
    __table_args__ = (
        UniqueConstraint("business_id", name="uq_supplier_profiles_business"),
        CheckConstraint(_in("status", SUPPLIER_STATUSES), name="status"),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")
    about: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    delivers: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    delivery_note: Mapped[str] = mapped_column(String(160), nullable=False, server_default="")
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", ondelete="SET NULL"))
    reason: Mapped[str | None] = mapped_column(String(20))


class SupplierPart(IdMixin, TimestampMixin, Base):
    __tablename__ = "supplier_parts"
    __table_args__ = (
        CheckConstraint(_in("part_grade", PART_GRADES), name="part_grade"),
        CheckConstraint(_in("status", PART_STATUSES), name="status"),
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("stock_qty >= 0", name="stock_qty"),
        CheckConstraint("warranty_days BETWEEN 0 AND 730", name="warranty_days"),
        Index("ix_supplier_parts_business", "business_id", "status", "last_confirmed_at"),
        Index("ix_supplier_parts_fresh", "status", "last_confirmed_at"),
        Index(
            "uq_supplier_parts_sku",
            "business_id",
            text("lower(sku)"),
            unique=True,
            postgresql_where=text("status = 'active' AND sku IS NOT NULL"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    category_id: Mapped[UUID] = mapped_column(UUIDType, _fk("categories"), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(60))
    sku: Mapped[str | None] = mapped_column(String(40))
    part_grade: Mapped[str] = mapped_column(String(16), nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    stock_qty: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="active")
    last_confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )


class SupplierPartModel(IdMixin, TimestampMixin, Base):
    """A device model this part fits."""

    __tablename__ = "supplier_part_models"
    __table_args__ = (
        UniqueConstraint("part_id", "device_model_id", name="uq_supplier_part_models_part"),
        Index("ix_supplier_part_models_model", "device_model_id"),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    part_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("supplier_parts", ondelete="CASCADE"), nullable=False
    )
    device_model_id: Mapped[UUID] = mapped_column(UUIDType, _fk("device_models"), nullable=False)


class PartReport(IdMixin, TimestampMixin, Base):
    """Another shop saying a listing is wrong. It stays open until the supplier reconfirms."""

    __tablename__ = "part_reports"
    __table_args__ = (
        CheckConstraint(_in("reason", REPORT_REASONS), name="reason"),
        Index(
            "uq_part_reports_open",
            "part_id",
            "reporter_business_id",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    part_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("supplier_parts", ondelete="CASCADE"), nullable=False
    )
    reporter_business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    reason: Mapped[str] = mapped_column(String(16), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PartSearch(IdMixin, TimestampMixin, Base):
    """Demand signal: at most one row per shop, device model, part kind and day."""

    __tablename__ = "part_searches"
    __table_args__ = (
        Index(
            "uq_part_searches_day",
            "business_id",
            "device_model_id",
            text("coalesce(category_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            "day",
            unique=True,
        ),
        Index("ix_part_searches_day", "day"),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    device_model_id: Mapped[UUID] = mapped_column(UUIDType, _fk("device_models"), nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("categories"))
    day: Mapped[date] = mapped_column(Date, nullable=False)
    unmet: Mapped[bool] = mapped_column(Boolean, nullable=False)


class PartSearchUsage(IdMixin, TimestampMixin, Base):
    """Searches per shop and hour, so the radar cannot be used to copy every price list."""

    __tablename__ = "part_search_usage"
    __table_args__ = (
        UniqueConstraint("business_id", "window_start", name="uq_part_search_usage_business"),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    window_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    searches: Mapped[int] = mapped_column(Integer, nullable=False)
