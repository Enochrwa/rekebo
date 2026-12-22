from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class MfaFactor(IdMixin, TimestampMixin, Base):
    """One second factor per person (S11-02). `kind` leaves room for passkeys later (ADR-0029).

    The secret is envelope-encrypted (field cipher), never stored or logged in clear. An
    unconfirmed factor (`confirmed_at` NULL) is an enrolment that has not been proven yet: it
    does not count as MFA and is replaced by the next enrolment attempt.
    """

    __tablename__ = "mfa_factors"
    __table_args__ = (
        CheckConstraint("kind IN ('totp')", name="kind"),
        Index("uq_mfa_factors_user", "user_id", unique=True),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(12), nullable=False, default="totp")
    secret_enc: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    key_id: Mapped[str] = mapped_column(String(32), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_step: Mapped[int] = mapped_column(BigInteger, nullable=False, default=-1)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MfaRecoveryCode(IdMixin, TimestampMixin, Base):
    """Single-use backup codes, stored only as keyed hashes."""

    __tablename__ = "mfa_recovery_codes"
    __table_args__ = (Index("ix_mfa_recovery_user", "user_id"),)

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    code_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
