"""Follows, shop posts, reports and promotions (Sprint 29, ADR-0046).

A follow is private to the person. A post belongs to one shop (`business_id`); other people never
read these tables directly: the feed and public pages run in the service, in the system context."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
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

FOLLOW_KINDS = ("shop", "device_model", "category")
POST_KINDS = ("update", "offer")
POST_STATUSES = ("published", "removed", "hidden")
REPORT_REASONS = ("spam", "scam", "offensive", "not_true", "other")

UUIDType = PG_UUID(as_uuid=True)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, *, ondelete: str = "RESTRICT") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


class Follow(IdMixin, TimestampMixin, Base):
    __tablename__ = "follows"
    __table_args__ = (
        CheckConstraint(_in("target_kind", FOLLOW_KINDS), name="target_kind"),
        Index("uq_follows_target", "user_id", "target_kind", "target_id", unique=True),
        Index("ix_follows_target", "target_kind", "target_id", "user_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    target_kind: Mapped[str] = mapped_column(String(12), nullable=False)
    target_id: Mapped[UUID] = mapped_column(UUIDType, nullable=False)
    promos_muted: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")


class ShopPost(IdMixin, TimestampMixin, Base):
    __tablename__ = "shop_posts"
    __table_args__ = (
        CheckConstraint(_in("kind", POST_KINDS), name="kind"),
        CheckConstraint(_in("lang", ("rw", "en", "fr")), name="lang"),
        CheckConstraint(_in("status", POST_STATUSES), name="status"),
        CheckConstraint("char_length(body) >= 10", name="body"),
        CheckConstraint("cardinality(photo_ids) <= 4", name="photo_ids"),
        Index("ix_shop_posts_business", "business_id", "published_at", "id"),
        Index(
            "ix_shop_posts_feed",
            "published_at",
            "id",
            postgresql_where=text("status = 'published'"),
        ),
    )

    business_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("businesses", ondelete="CASCADE"), nullable=False
    )
    author_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    body: Mapped[str] = mapped_column(String(800), nullable=False)
    lang: Mapped[str] = mapped_column(String(2), nullable=False)
    category_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("categories"))
    device_model_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("device_models"))
    photo_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(UUIDType), nullable=False, server_default=text("'{}'")
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="published")
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hidden_reason: Mapped[str | None] = mapped_column(String(200))


class PostReport(IdMixin, TimestampMixin, Base):
    __tablename__ = "post_reports"
    __table_args__ = (
        CheckConstraint(_in("reason", REPORT_REASONS), name="reason"),
        Index("uq_post_reports_reporter", "post_id", "reporter_user_id", unique=True),
        Index("ix_post_reports_open", "created_at", postgresql_where=text("resolved_at IS NULL")),
    )

    post_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("shop_posts", ondelete="CASCADE"), nullable=False
    )
    reporter_user_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("users", ondelete="CASCADE"), nullable=False
    )
    reason: Mapped[str] = mapped_column(String(20), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PostPromotion(IdMixin, TimestampMixin, Base):
    """One promotion per post. Holds counts only: who received it is in the delivery log."""

    __tablename__ = "post_promotions"
    __table_args__ = (
        Index("uq_post_promotions_post", "post_id", unique=True),
        Index("ix_post_promotions_business", "business_id", "created_at"),
    )

    post_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("shop_posts", ondelete="CASCADE"), nullable=False
    )
    business_id: Mapped[UUID] = mapped_column(
        UUIDType, _fk("businesses", ondelete="CASCADE"), nullable=False
    )
    requested_by_user_id: Mapped[UUID | None] = mapped_column(
        UUIDType, _fk("users", ondelete="SET NULL")
    )
    audience: Mapped[int] = mapped_column(Integer, nullable=False)
    queued: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    skipped: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
