from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, LargeBinary, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

OTP_PURPOSES = ("login", "guest_request")
OTP_CHANNELS = ("whatsapp", "sms", "console")


class OtpChallenge(IdMixin, TimestampMixin, Base):
    """A one-time code sent to `identifier`. Retention 24 h (data-model §7).

    The code itself is never stored: `code_hash = HMAC(secret, id, identifier, code)`.
    Throttle counters are derived from these rows (see service/throttle.py).
    """

    __tablename__ = "otp_challenges"
    __table_args__ = (
        CheckConstraint("purpose IN ('login', 'guest_request')", name="purpose"),
        CheckConstraint("channel IN ('whatsapp', 'sms', 'console')", name="channel"),
        CheckConstraint("attempts >= 0", name="attempts"),
        Index("ix_otp_challenges_identifier_created", "identifier", "created_at"),
        Index("ix_otp_challenges_ip_created", "ip_hash", "created_at"),
        Index("ix_otp_challenges_channel_created", "channel", "created_at"),
    )

    identifier: Mapped[str] = mapped_column(Text, nullable=False)  # E.164
    purpose: Mapped[str] = mapped_column(String(16), nullable=False, server_default="login")
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    code_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")
    max_attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="5")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ip_hash: Mapped[str | None] = mapped_column(String(32))
