from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, LargeBinary, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

REVOKE_REASONS = ("logout", "user_revoked", "reuse_detected", "admin", "expired")


class AuthSession(IdMixin, TimestampMixin, Base):
    """One row per issued refresh token. Rotation links rows into a *family* = one login/device.

    `family_id` is what clients see as the session id. Only the HEAD of a family (not rotated,
    not revoked) can be exchanged; presenting an already-rotated token is reuse (ADR-0006).
    Refresh tokens are stored as SHA-256 only.
    """

    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint(
            "revoked_reason IS NULL OR revoked_reason IN "
            "('logout','user_revoked','reuse_detected','admin','expired')",
            name="revoked_reason",
        ),
        Index("uq_sessions_refresh_hash", "refresh_hash", unique=True),
        Index("ix_sessions_user_family", "user_id", "family_id"),
        Index("ix_sessions_family", "family_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    refresh_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    device_label: Mapped[str | None] = mapped_column(String(80))
    client: Mapped[str | None] = mapped_column(
        String(80)
    )  # X-Client, e.g. "mobile/1.0.0 (android 14)"
    ip_hash: Mapped[str | None] = mapped_column(String(32))
    family_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    rotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[str | None] = mapped_column(String(16))
    # When this device last proved its second factor (S11-02). Carried to the next token in
    # the family on every refresh, so a staff member verifies once per MFA window, not per refresh.
    mfa_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
