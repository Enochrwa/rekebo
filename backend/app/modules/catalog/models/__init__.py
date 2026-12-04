from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB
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
