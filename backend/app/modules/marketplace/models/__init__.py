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


TRADE_IN_STATUSES = ("open", "accepted", "completed", "cancelled", "expired")
OFFER_STATUSES = ("offered", "accepted", "declined", "withdrawn")


class TradeIn(IdMixin, TimestampMixin, Base):
    """A person asking shops what they would pay for a device they hold (Sprint 20, ADR-0039).
    It belongs to the person: no shop owns it, and it carries no name or phone number."""

    __tablename__ = "trade_ins"
    __table_args__ = (
        CheckConstraint(_in("status", TRADE_IN_STATUSES), name="status"),
        CheckConstraint("grade IN ('a','b','c','d')", name="grade"),
        Index("ix_trade_ins_owner", "owner_ref", "id"),
        Index("ix_trade_ins_board", "status", "district_id", "id"),
        Index("ix_trade_ins_model", "device_model_id", "completed_at"),
        Index(
            "uq_trade_ins_device_live",
            "device_id",
            unique=True,
            postgresql_where=text("status IN ('open','accepted') AND device_id IS NOT NULL"),
        ),
    )

    owner_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", ondelete="SET NULL"))
    device_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("devices", ondelete="SET NULL"))
    category_id: Mapped[UUID] = mapped_column(UUIDType, _fk("categories"), nullable=False)
    device_model_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("device_models"))
    district_id: Mapped[UUID] = mapped_column(UUIDType, _fk("admin_areas"), nullable=False)
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    grade: Mapped[str] = mapped_column(String(1), nullable=False)
    note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    target_listing_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("device_listings", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="open")
    accepted_offer_id: Mapped[UUID | None] = mapped_column(UUIDType)
    transfer_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("device_transfers", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TradeInOffer(IdMixin, TimestampMixin, Base):
    __tablename__ = "trade_in_offers"
    __table_args__ = (
        CheckConstraint(_in("status", OFFER_STATUSES), name="status"),
        CheckConstraint("amount > 0", name="amount"),
        CheckConstraint("revised_amount IS NULL OR revised_amount > 0", name="revised_amount"),
        Index("ix_trade_in_offers_shop", "business_id", "trade_in_id"),
        Index(
            "uq_trade_in_offers_live",
            "trade_in_id",
            "business_id",
            unique=True,
            postgresql_where=text("status IN ('offered','accepted')"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(UUIDType, _fk("businesses"), nullable=False)
    trade_in_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("trade_ins", ondelete="CASCADE"), nullable=False
    )
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="offered")
    revised_amount: Mapped[int | None] = mapped_column(BigInteger)
    revision_note: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
