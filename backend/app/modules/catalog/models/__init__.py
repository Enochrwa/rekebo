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
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

CATEGORY_KINDS = ("service", "product", "part", "device")


class Category(IdMixin, TimestampMixin, Base):
    """Category tree. New categories are rows, never code (data-model §2)."""

    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint("kind IN ('service','product','part','device')", name="kind"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug"),
        Index("uq_categories_slug", "slug", unique=True),
        Index("ix_categories_parent", "parent_id"),
    )

    parent_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT")
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    slug: Mapped[str] = mapped_column(String(60), nullable=False)
    # {"en": "...", "fr": "...", "rw": "..."}; a missing language falls back to en then fr.
    names: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


ITEM_STATUSES = ("draft", "active", "hidden", "archived")
GRADES = ("new", "like_new", "good", "fair", "for_parts")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class CatalogItem(IdMixin, TimestampMixin, Base):
    """A service, product, part or device a shop offers (data-model §2 'Catalogue').

    Prices are whole RWF (ADR-0010). `price_min`/`price_max` is a band; both NULL means "ask the
    shop". `last_confirmed_at` is the freshness signal shown to customers ("price confirmed 3 days
    ago") and the owner's one-tap "still correct" button."""

    __tablename__ = "catalog_items"
    __table_args__ = (
        CheckConstraint(_in("type", CATEGORY_KINDS), name="type"),
        CheckConstraint(_in("status", ITEM_STATUSES), name="status"),
        CheckConstraint("grade IS NULL OR " + _in("grade", GRADES), name="grade"),
        CheckConstraint("char_length(title) BETWEEN 3 AND 120", name="title_length"),
        CheckConstraint("lang IN ('rw','en','fr','sw')", name="lang"),
        CheckConstraint("currency ~ '^[A-Z]{3}$'", name="currency"),
        CheckConstraint("price_min IS NULL OR price_min >= 0", name="price_min"),
        CheckConstraint("price_max IS NULL OR price_min IS NOT NULL", name="price_band"),
        CheckConstraint("price_max IS NULL OR price_max >= price_min", name="price_order"),
        CheckConstraint("stock IS NULL OR stock >= 0", name="stock"),
        Index("ix_catalog_items_business_status", "business_id", "status"),
        Index("ix_catalog_items_category", "category_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    template_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("listing_templates.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    price_min: Mapped[int | None] = mapped_column(BigInteger)
    price_max: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    grade: Mapped[str | None] = mapped_column(String(12))
    stock: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="active")
    last_confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    compatible_model_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    # Free-form facts collected by a template (brand, model, ...). Never trusted for security.
    attributes: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class CatalogItemPhoto(IdMixin, TimestampMixin, Base):
    __tablename__ = "catalog_item_photos"
    __table_args__ = (
        Index("uq_catalog_item_photos_pair", "item_id", "media_id", unique=True),
        Index("ix_catalog_item_photos_item", "item_id", "position"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("catalog_items.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")


class ListingTemplate(IdMixin, TimestampMixin, Base):
    """'Photo to listing' without AI (S3-01): a template turns a photo plus two or three answers
    into a well-formed listing. Templates are data — new ones need rows, not code.

    `titles`/`descriptions`: {lang: "Screen replacement for {brand} {model}"}; placeholders are
    field keys. `fields`: [{key, kind: text|select, required, options?, label: {lang: ...}}]."""

    __tablename__ = "listing_templates"
    __table_args__ = (
        CheckConstraint(_in("type", CATEGORY_KINDS), name="type"),
        CheckConstraint("grade IS NULL OR " + _in("grade", GRADES), name="grade"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug"),
        Index("uq_listing_templates_slug", "slug", unique=True),
        Index("ix_listing_templates_category", "category_id"),
    )

    slug: Mapped[str] = mapped_column(String(60), nullable=False)
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    titles: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    descriptions: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    fields: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    grade: Mapped[str | None] = mapped_column(String(12))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
