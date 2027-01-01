"""New arrivals, drops, saved items and alerts (Sprint 30, ADR-0047).

An arrival belongs to one shop (`business_id`). What a person saves, waits for, switches on or is
told about is theirs alone. Public pages and fan-out read through the service in the system
context; no other person's session reads these tables."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

CONDITIONS = ("new", "refurbished", "used")
STATUSES = ("published", "removed", "hidden")
WATCH_KINDS = ("saved", "reminder")
ALERT_REASONS = ("new", "drop", "restock", "price_drop", "upgrade")
REPORT_REASONS = ("spam", "scam", "offensive", "not_true", "other")

UUIDType = PG_UUID(as_uuid=True)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, *, ondelete: str = "RESTRICT") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


class Arrival(IdMixin, TimestampMixin, Base):
    __tablename__ = "arrivals"
    __table_args__ = (
        CheckConstraint(_in("condition", CONDITIONS), name="condition"),
        CheckConstraint(_in("status", STATUSES), name="status"),
        CheckConstraint(_in("lang", ("rw", "en", "fr")), name="lang"),
        CheckConstraint("char_length(title) >= 3", name="title"),
        CheckConstraint("price > 0", name="price"),
        CheckConstraint("lowest_price > 0 AND lowest_price <= price", name="lowest_price"),
        CheckConstraint("previous_price > price", name="previous_price"),
        CheckConstraint("quantity >= 0", name="quantity"),
        CheckConstraint("cardinality(photo_ids) BETWEEN 1 AND 4", name="photo_ids"),
        CheckConstraint("cardinality(sizes) <= 20", name="sizes"),
        Index("ix_arrivals_business", "business_id", "released_at", "id"),
        Index(
            "ix_arrivals_live", "released_at", "id", postgresql_where=text("status = 'published'")
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("businesses", ondelete="CASCADE"), nullable=False
    )
    author_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", ondelete="SET NULL"))
    category_id: Mapped[UUID] = mapped_column(UUIDType, _fk("categories"), nullable=False)
    device_model_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("device_models"))
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(800), nullable=False, server_default="")
    lang: Mapped[str] = mapped_column(String(2), nullable=False)
    condition: Mapped[str] = mapped_column(String(12), nullable=False)
    price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # The lowest price this item has ever been listed at: only going below it is a price drop.
    lowest_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    previous_price: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    sizes: Mapped[list[str]] = mapped_column(
        ARRAY(String(12)), nullable=False, server_default=text("'{}'")
    )
    photo_ids: Mapped[list[UUID]] = mapped_column(ARRAY(UUIDType), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="published")
    # When it goes on sale. In the future for an upcoming drop.
    released_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_drop: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    announced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(200))


class ArrivalWatch(IdMixin, TimestampMixin, Base):
    """A saved item, or a "Notify me" on a drop."""

    __tablename__ = "arrival_watches"
    __table_args__ = (
        CheckConstraint(_in("kind", WATCH_KINDS), name="kind"),
        Index("uq_arrival_watches", "user_id", "arrival_id", "kind", unique=True),
        Index("ix_arrival_watches_arrival", "arrival_id", "kind", "user_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    arrival_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("arrivals", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False)


class ArrivalPreference(IdMixin, TimestampMixin, Base):
    __tablename__ = "arrival_preferences"
    __table_args__ = (Index("uq_arrival_preferences_user", "user_id", unique=True),)

    user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    follow_alerts: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    push_new: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    upgrade_suggestions: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )


class ArrivalAlert(IdMixin, TimestampMixin, Base):
    """What a person has been told, so nothing repeats and the daily cap holds."""

    __tablename__ = "arrival_alerts"
    __table_args__ = (
        CheckConstraint(_in("reason", ALERT_REASONS), name="reason"),
        Index("ix_arrival_alerts_user", "user_id", "created_at"),
        Index("ix_arrival_alerts_arrival", "arrival_id", "user_id", "reason"),
    )

    user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    arrival_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("arrivals", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(12), nullable=False)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ArrivalReport(IdMixin, TimestampMixin, Base):
    __tablename__ = "arrival_reports"
    __table_args__ = (
        CheckConstraint(_in("reason", REPORT_REASONS), name="reason"),
        Index("uq_arrival_reports_reporter", "arrival_id", "reporter_user_id", unique=True),
        Index(
            "ix_arrival_reports_open", "created_at", postgresql_where=text("resolved_at IS NULL")
        ),
    )

    arrival_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("arrivals", ondelete="CASCADE"), nullable=False
    )
    reporter_user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
