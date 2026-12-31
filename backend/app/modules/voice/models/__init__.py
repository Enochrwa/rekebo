"""Sauti pilot measurements (Sprint 24). No audio and no words are ever stored."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class VoiceAttempt(IdMixin, TimestampMixin, Base):
    __tablename__ = "voice_attempts"
    __table_args__ = (
        Index("ix_voice_attempts_user", "user_id", "created_at"),
        Index("ix_voice_attempts_created", "created_at"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    language: Mapped[str] = mapped_column(String(2))
    provider: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(10), server_default="pending")
    audio_bytes: Mapped[int] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    found: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    corrected: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
