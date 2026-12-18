"""Append-only, hash-chained Passport events (ADR-0011).

Payloads hold ids, codes and small numbers only: never a name, a phone number, an IMEI or free
text. That is what lets an erasure request leave the chain valid. UPDATE, DELETE and TRUNCATE are
revoked and trigger-guarded; a correction is a new event.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin

SUBJECT_TYPES = ("device",)
EVENT_TYPES = (
    "registered",
    "assessed",
    "inspected",
    "repaired",
    "part_replaced",
    "upgraded",
    "transferred",
    "warranty_added",
    "correction",
    "disposed",
)
TRUTH_LABELS = ("measured", "inspected", "reported", "manufacturer", "estimated")
RECORDER_TYPES = ("business", "user", "system")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class PassportEvent(IdMixin, Base):
    __tablename__ = "passport_events"
    __table_args__ = (
        CheckConstraint(_in("subject_type", SUBJECT_TYPES), name="subject_type"),
        CheckConstraint(_in("type", EVENT_TYPES), name="type"),
        CheckConstraint(_in("truth_label", TRUTH_LABELS), name="truth_label"),
        CheckConstraint(_in("recorded_by_type", RECORDER_TYPES), name="recorded_by_type"),
        CheckConstraint("seq >= 1", name="seq"),
        CheckConstraint(
            "octet_length(prev_hash) = 32 AND octet_length(hash) = 32", name="hash_length"
        ),
        Index("uq_passport_events_chain", "subject_type", "subject_id", "seq", unique=True),
        Index("ix_passport_events_business", "recorded_by_id", "recorded_at"),
    )

    subject_type: Mapped[str] = mapped_column(String(10), nullable=False)
    subject_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    seq: Mapped[int] = mapped_column(BigInteger, nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    schema_version: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="1")
    payload: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False)
    truth_label: Mapped[str] = mapped_column(String(12), nullable=False)
    recorded_by_type: Mapped[str] = mapped_column(String(8), nullable=False)
    recorded_by_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    signer_type: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default="platform_on_behalf"
    )
    prev_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    signature: Mapped[bytes] = mapped_column(LargeBinary(64), nullable=False)
    key_id: Mapped[str] = mapped_column(String(40), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PassportVerification(IdMixin, Base):
    """One run of the nightly integrity check."""

    __tablename__ = "passport_verifications"
    __table_args__ = (Index("ix_passport_verifications_started", "started_at"),)

    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    subjects: Mapped[int] = mapped_column(Integer, nullable=False)
    events: Mapped[int] = mapped_column(Integer, nullable=False)
    failures: Mapped[int] = mapped_column(Integer, nullable=False)
    failed: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False)
