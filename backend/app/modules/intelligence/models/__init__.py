"""Intelligence v1 (S12, ADR-0031): curated model profiles, guided health checks, reminders."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

PROFILE_STATUSES = ("draft", "published")
PROFILE_LABELS = ("manufacturer", "reported", "estimated")
REMINDER_KINDS = ("warranty_expiry", "battery_check")
REMINDER_STATUSES = ("scheduled", "sent", "dismissed", "cancelled")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _uuid_fk(target: str, ondelete: str = "CASCADE", **kw: Any) -> Any:
    return mapped_column(PG_UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), **kw)


class DeviceModelProfile(IdMixin, TimestampMixin, Base):
    __tablename__ = "device_model_profiles"
    __table_args__ = (
        CheckConstraint(_in("status", PROFILE_STATUSES), name="status"),
        CheckConstraint(_in("truth_label", PROFILE_LABELS), name="truth_label"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug"),
        CheckConstraint("truth_label <> 'manufacturer' OR source_note IS NOT NULL", name="source"),
        Index("uq_device_model_profiles_model", "model_id", unique=True),
        Index("uq_device_model_profiles_slug", "slug", unique=True),
    )

    model_id: Mapped[UUID] = _uuid_fk("device_models.id", nullable=False)
    slug: Mapped[str] = mapped_column(String(110), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="draft")
    truth_label: Mapped[str] = mapped_column(String(12), nullable=False)
    source_note: Mapped[str | None] = mapped_column(String(200))
    release_year: Mapped[int | None] = mapped_column(Integer)
    support_until: Mapped[date | None] = mapped_column(Date)
    specs: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False, server_default="[]")
    # Each list holds {"en": ..., "fr": ..., "rw": ...} entries; English is required.
    strengths: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    limits: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False, server_default="[]")
    common_issues: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    care_tips: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, server_default="[]"
    )
    updated_by: Mapped[UUID | None] = _uuid_fk("users.id", "SET NULL")


class HealthCheck(IdMixin, Base):
    __tablename__ = "health_checks"
    __table_args__ = (
        CheckConstraint("overall IN ('good', 'watch', 'act')", name="overall"),
        Index("ix_health_checks_device", "device_id", "created_at"),
    )

    device_id: Mapped[UUID] = _uuid_fk("devices.id", nullable=False)
    owner_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    answers: Mapped[dict[str, str]] = mapped_column(JSONB, nullable=False)
    findings: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False)
    overall: Mapped[str] = mapped_column(String(5), nullable=False)
    screenshot_media_id: Mapped[UUID | None] = _uuid_fk("media_assets.id", "SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ReminderPref(IdMixin, TimestampMixin, Base):
    """Opt-in. No row, or both switches off, means Rekebo never sends a reminder."""

    __tablename__ = "reminder_prefs"
    __table_args__ = (
        CheckConstraint("battery_interval_days BETWEEN 30 AND 365", name="interval"),
        CheckConstraint("warranty_lead_days BETWEEN 1 AND 60", name="lead"),
        Index("uq_reminder_prefs_user", "user_id", unique=True),
    )

    user_id: Mapped[UUID] = _uuid_fk("users.id", nullable=False)
    warranty: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    battery: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    battery_interval_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="90")
    warranty_lead_days: Mapped[int] = mapped_column(Integer, nullable=False, server_default="14")


class Reminder(IdMixin, TimestampMixin, Base):
    __tablename__ = "reminders"
    __table_args__ = (
        CheckConstraint(_in("kind", REMINDER_KINDS), name="kind"),
        CheckConstraint(_in("status", REMINDER_STATUSES), name="status"),
        Index("uq_reminders_source", "device_id", "owner_ref", "kind", "source_ref", unique=True),
        Index("ix_reminders_due", "status", "due_at"),
        Index("ix_reminders_owner", "owner_ref", "due_at"),
    )

    device_id: Mapped[UUID] = _uuid_fk("devices.id", nullable=False)
    user_id: Mapped[UUID] = _uuid_fk("users.id", nullable=False)
    owner_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(40), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # For a warranty reminder: the day the cover ends.
    expires_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="scheduled")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
