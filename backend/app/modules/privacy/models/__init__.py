"""Data-subject rights (S8-05): export and erase, Law No. 058/2021 (access, portability, erasure).

`data_exports` tracks one bundle per request; the bundle itself sits in private storage and is
deleted when it expires. `deletion_requests` is a grace period (the person can change their mind),
then a worker anonymises. Neither table stores personal data: they hold ids, states and counts.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

EXPORT_STATUSES = ("queued", "ready", "failed", "expired")
DELETION_STATUSES = ("pending", "cancelled", "done")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class DataExport(IdMixin, TimestampMixin, Base):
    __tablename__ = "data_exports"
    __table_args__ = (
        CheckConstraint(_in("status", EXPORT_STATUSES), name="status"),
        Index("ix_data_exports_user", "user_id", "created_at"),
        Index("ix_data_exports_expiry", "expires_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(8), nullable=False, server_default="queued")
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payload: Mapped[str | None] = mapped_column(Text)
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(String(80))
    downloaded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeletionRequest(IdMixin, TimestampMixin, Base):
    __tablename__ = "deletion_requests"
    __table_args__ = (
        CheckConstraint(_in("status", DELETION_STATUSES), name="status"),
        Index(
            "uq_deletion_requests_pending",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "ix_deletion_requests_due",
            "scheduled_for",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
