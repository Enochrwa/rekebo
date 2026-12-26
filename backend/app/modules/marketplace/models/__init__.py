"""Second-Life listings (Sprint 19, ADR-0038). A listing belongs to one shop (`business_id`).
Other people never read these tables directly: browsing runs in the service, in the system
context, and returns only published listings."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

LISTING_STATUSES = ("draft", "published", "sold", "withdrawn")
REPORT_REASONS = ("not_as_described", "suspected_stolen", "scam", "already_sold", "other")

UUIDType = PG_UUID(as_uuid=True)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, *, ondelete: str = "RESTRICT") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


class DeviceListing(IdMixin, TimestampMixin, Base):
    __tablename__ = "device_listings"
    __table_args__ = (
        CheckConstraint(_in("status", LISTING_STATUSES), name="status"),
        CheckConstraint("declared_grade IN ('a','b','c','d')", name="declared_grade"),
        CheckConstraint(
            "inspected_grade IS NULL OR inspected_grade IN ('a','b','c','d')",
            name="inspected_grade",
        ),
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("warranty_days BETWEEN 0 AND 365", name="warranty_days"),
        CheckConstraint("cardinality(photo_ids) <= 8", name="photo_ids"),
        CheckConstraint("status <> 'published' OR confirmed_at IS NOT NULL", name="confirmed"),
        Index("ix_device_listings_business", "business_id", "status"),
        Index("ix_device_listings_browse", "status", "category_id", "id"),
        Index(
            "uq_device_listings_device_published",
            "device_id",
            unique=True,
            postgresql_where=text("status = 'published' AND device_id IS NOT NULL"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )
    category_id: Mapped[UUID] = mapped_column(UUIDType, _fk("categories"), nullable=False)
    device_model_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("device_models"))
    district_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("admin_areas"))
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), nullable=False, server_default="")
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    declared_grade: Mapped[str] = mapped_column(String(1), nullable=False)
    declared_checks: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    defects: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    parts_replaced: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    photo_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(UUIDType), nullable=False, server_default=text("'{}'::uuid[]")
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="draft")
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(10))  # 'reports' | 'staff'
    # Link to the device's Passport. `device_owner_ref` is who held it when it was linked: if the
    # device moves on, the listing stops being shown.
    device_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("devices", ondelete="SET NULL"))
    device_owner_ref: Mapped[str | None] = mapped_column(String(80))
    inspection_checks: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    inspected_grade: Mapped[str | None] = mapped_column(String(1))
    inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inspected_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )
    transfer_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("device_transfers", ondelete="SET NULL")
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ListingReport(IdMixin, TimestampMixin, Base):
    __tablename__ = "listing_reports"
    __table_args__ = (
        CheckConstraint(_in("reason", REPORT_REASONS), name="reason"),
        Index(
            "uq_listing_reports_open",
            "listing_id",
            "reporter_user_id",
            unique=True,
            postgresql_where=text("resolved_at IS NULL"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    listing_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("device_listings", ondelete="CASCADE"), nullable=False
    )
    reporter_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
