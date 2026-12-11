from datetime import datetime
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class SearchSynonym(IdMixin, TimestampMixin, Base):
    """A group of interchangeable words (rw/fr/en, slang, common misspellings): searching for any
    one finds documents containing any other. Terms are stored normalised (lower-case, unaccented).
    Edited by admins/migrations; the app role only reads."""

    __tablename__ = "search_synonyms"
    __table_args__ = (
        CheckConstraint("cardinality(terms) >= 2", name="terms_count"),
        Index("ix_search_synonyms_terms", "terms", postgresql_using="gin"),
    )

    terms: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class SearchDocument(IdMixin, Base):
    """Denormalised, PUBLIC-ONLY search row (data-model §6). One row per active shop and one per
    active catalogue item of an active shop. Rebuilt by the owning services in the same transaction
    that changes the source row; `scripts/reindex_search.py` rebuilds everything."""

    __tablename__ = "search_documents"
    __table_args__ = (
        CheckConstraint("doc_type IN ('shop','item')", name="doc_type"),
        Index(
            "uq_search_documents_shop",
            "business_id",
            unique=True,
            postgresql_where=text("doc_type = 'shop'"),
        ),
        Index(
            "uq_search_documents_item",
            "item_id",
            unique=True,
            postgresql_where=text("doc_type = 'item'"),
        ),
        Index(
            "ix_search_documents_text",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
        Index("ix_search_documents_location", "location", postgresql_using="gist"),
        Index("ix_search_documents_district", "district_id"),
        Index("ix_search_documents_categories", "category_ids", postgresql_using="gin"),
        Index("ix_search_documents_business", "business_id"),
    )

    doc_type: Mapped[str] = mapped_column(String(5), nullable=False)
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    item_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("catalog_items.id", ondelete="CASCADE")
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    search_text: Mapped[str] = mapped_column(Text, nullable=False)
    category_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    district_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("admin_areas.id", ondelete="SET NULL")
    )
    location = mapped_column(Geography("POINT", srid=4326, spatial_index=False), nullable=True)
    location_is_pin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    tier_rank: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    boosted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    item_type: Mapped[str | None] = mapped_column(String(16))
    price_min: Mapped[int | None] = mapped_column(BigInteger)
    price_max: Mapped[int | None] = mapped_column(BigInteger)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
