from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class PrivacyNoticeVersion(IdMixin, TimestampMixin, Base):
    """Versioned consent purposes (privacy-notice versioning, S1-04). Data, not code: adding a
    purpose or bumping a version is a row, and re-prompts every user whose consent is older."""

    __tablename__ = "privacy_notice_versions"
    __table_args__ = (
        Index("uq_privacy_notice_versions_purpose_version", "purpose", "version", unique=True),
    )

    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    text_sha256: Mapped[str | None] = mapped_column(String(64))


class Consent(IdMixin, TimestampMixin, Base):
    """Consent ledger: purpose-specific, versioned, revocable. A grant is a row; a revocation sets
    `revoked_at` (history is kept as evidence — nothing is deleted)."""

    __tablename__ = "consents"
    __table_args__ = (
        ForeignKeyConstraint(
            ["purpose", "version"],
            ["privacy_notice_versions.purpose", "privacy_notice_versions.version"],
            name="fk_consents_purpose_version_privacy_notice_versions",
        ),
        Index(
            "uq_consents_one_active",
            "subject_user_id",
            "purpose",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_consents_subject", "subject_user_id"),
    )

    subject_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    evidence: Mapped[dict[str, object]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
