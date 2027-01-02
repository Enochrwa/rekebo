from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

PURPOSES = (
    "shop_logo",
    "shop_cover",
    "shop_photo",
    "request_photo",
    "evidence",
    "message_photo",
    "receipt",
    "listing_photo",
    "post_photo",
    "arrival_photo",
    "story_photo",
    "inspection_photo",
)
STATUSES = ("pending", "ready", "rejected")


class MediaAsset(IdMixin, TimestampMixin, Base):
    """An uploaded image. Raw uploads land in the PRIVATE bucket under `incoming/`; only
    sanitised (EXIF-stripped, re-encoded) variants are ever written to the public bucket.
    No `business_id`: assets are owned by the uploading user; businesses reference them."""

    __tablename__ = "media_assets"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('shop_logo','shop_cover','shop_photo','request_photo','evidence',"
            "'message_photo','receipt','listing_photo','inspection_photo','post_photo',"
            "'arrival_photo','story_photo')",
            name="purpose",
        ),
        CheckConstraint("classification IN ('C0','C2')", name="classification"),
        CheckConstraint("status IN ('pending','ready','rejected')", name="status"),
        CheckConstraint("num_nonnulls(owner_user_id, guest_ref) = 1", name="one_owner"),
        Index("ix_media_assets_owner_status", "owner_user_id", "status"),
        Index("ix_media_assets_expires", "expires_at"),
    )

    owner_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    # A guest (phone verified, no account) may own request photos only (S4-03).
    guest_ref: Mapped[str | None] = mapped_column(String(80))
    purpose: Mapped[str] = mapped_column(String(20), nullable=False)
    classification: Mapped[str] = mapped_column(String(2), nullable=False)
    bucket: Mapped[str] = mapped_column(String(10), nullable=False)  # 'public' | 'private'
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")
    declared_content_type: Mapped[str] = mapped_column(String(40), nullable=False)
    declared_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    variants: Mapped[dict[str, dict[str, object]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    reject_reason: Mapped[str | None] = mapped_column(Text)
    scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
