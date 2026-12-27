"""Device registry, ownership history, share grants and transfers (S7-01, S7-05).

`devices` holds only what belongs to the thing itself and follows it to a new owner. Everything
personal (nickname, where and for how much it was bought, the receipt, notes) hangs off the
*ownership* row, so a transfer can never hand one owner's data to the next.
"""

from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

DEVICE_STATUSES = ("active", "retired", "disposed")
ACQUIRED_FROM = ("shop_new", "shop_used", "private", "gift", "other")
OWNERSHIP_SOURCES = ("registered", "repair", "transfer")
SCOPES = ("identity", "health", "history", "value")
GRANTEE_TYPES = ("link", "business")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, ondelete: str = "CASCADE") -> ForeignKey:
    return ForeignKey(target, ondelete=ondelete)


class DeviceModel(IdMixin, Base):
    """Reference list of common models. Names only: specifications come with curation (S12)."""

    __tablename__ = "device_models"
    __table_args__ = (Index("uq_device_models_name", "category_id", "brand", "name", unique=True),)

    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("categories.id", "RESTRICT"), nullable=False
    )
    brand: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")


class Device(IdMixin, TimestampMixin, Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(_in("status", DEVICE_STATUSES), name="status"),
        CheckConstraint("chain_seq >= 0", name="chain_seq"),
        Index("uq_devices_public_code", "public_code", unique=True),
        Index(
            "uq_devices_imei_active",
            "imei_blind_idx",
            unique=True,
            postgresql_where=text("status = 'active' AND imei_blind_idx IS NOT NULL"),
        ),
        Index("ix_devices_serial", "serial_blind_idx"),
    )

    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("categories.id", "RESTRICT"), nullable=False
    )
    model_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), _fk("device_models.id", "RESTRICT")
    )
    brand: Mapped[str | None] = mapped_column(String(40))
    model_name: Mapped[str | None] = mapped_column(String(60))
    imei_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    imei_blind_idx: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    serial_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    serial_blind_idx: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    enc_key_id: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="active")
    # Created from a finished repair and not yet described by its owner.
    provisional: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    # The redacted history on the public QR page. The owner can switch it off.
    public_history: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    chain_seq: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    chain_head: Mapped[bytes | None] = mapped_column(LargeBinary(32))


class DeviceOwnership(IdMixin, Base):
    """Who holds the device, from when to when. `owner_ref` is the RLS key (`u:<id>` or
    `g:<phone HMAC>`); NULL means nobody has claimed it (a walk-in without a phone proof)."""

    __tablename__ = "device_ownerships"
    __table_args__ = (
        CheckConstraint(_in("source", OWNERSHIP_SOURCES), name="source"),
        CheckConstraint(
            f"acquired_from IS NULL OR {_in('acquired_from', ACQUIRED_FROM)}", name="acquired_from"
        ),
        CheckConstraint("price_amount IS NULL OR price_amount >= 0", name="price"),
        Index(
            "uq_device_ownerships_current",
            "device_id",
            unique=True,
            postgresql_where=text("valid_to IS NULL"),
        ),
        Index("ix_device_ownerships_owner", "owner_ref", "valid_from"),
    )

    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("devices.id"), nullable=False
    )
    owner_ref: Mapped[str | None] = mapped_column(String(80))
    owner_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), _fk("users.id", "SET NULL")
    )
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    nickname: Mapped[str | None] = mapped_column(String(40))
    acquired_on: Mapped[date | None] = mapped_column(Date)
    acquired_from: Mapped[str | None] = mapped_column(String(10))
    price_amount: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="RWF")
    receipt_media_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), _fk("media_assets.id", "SET NULL")
    )


class DeviceNote(IdMixin, Base):
    """The owner's own words: mutable, private, and never part of the signed history."""

    __tablename__ = "device_notes"
    __table_args__ = (
        CheckConstraint("char_length(body) BETWEEN 1 AND 500", name="body_length"),
        Index("ix_device_notes_ownership", "ownership_id", "created_at"),
    )

    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("devices.id"), nullable=False
    )
    ownership_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("device_ownerships.id"), nullable=False
    )
    owner_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    body: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class DeviceRepair(IdMixin, TimestampMixin, Base):
    """Which device a service request is about. One request has at most one ticket, so this links
    a repair to a Passport whether the customer chooses before or after the work."""

    __tablename__ = "device_repairs"
    __table_args__ = (
        Index("uq_device_repairs_request", "request_id", unique=True),
        Index("ix_device_repairs_device", "device_id"),
        Index(
            "uq_device_repairs_ticket",
            "recorded_ticket_id",
            unique=True,
            postgresql_where=text("recorded_ticket_id IS NOT NULL"),
        ),
        Index("ix_device_repairs_business", "business_ref", "device_id"),
    )

    request_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("requests.id"), nullable=False
    )
    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("devices.id"), nullable=False
    )
    owner_ref: Mapped[str | None] = mapped_column(String(80))
    # Set once the finished ticket has been written into the history. Deliberately not named
    # `business_id`: the shop is a participant here, not the tenant that owns the row.
    business_ref: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), _fk("businesses.id", "SET NULL")
    )
    recorded_ticket_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))


class ShareGrant(IdMixin, Base):
    __tablename__ = "share_grants"
    __table_args__ = (
        CheckConstraint(_in("grantee_type", GRANTEE_TYPES), name="grantee_type"),
        CheckConstraint(
            "(grantee_type = 'link' AND token_hash IS NOT NULL AND grantee_id IS NULL) OR "
            "(grantee_type = 'business' AND grantee_id IS NOT NULL AND token_hash IS NULL)",
            name="grantee",
        ),
        CheckConstraint(
            "scope <@ ARRAY['identity','health','history','value']::varchar[] "
            "AND cardinality(scope) >= 1",
            name="scope",
        ),
        Index("uq_share_grants_token", "token_hash", unique=True),
        Index("ix_share_grants_device", "device_id", "created_at"),
        Index("ix_share_grants_grantee", "grantee_id", "expires_at"),
    )

    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("devices.id"), nullable=False
    )
    owner_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    grantee_type: Mapped[str] = mapped_column(String(8), nullable=False)
    grantee_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    token_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    scope: Mapped[list[str]] = mapped_column(ARRAY(String(10)), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeviceTransfer(IdMixin, Base):
    """A one-time code the owner hands to the next owner. Only its hash is stored."""

    __tablename__ = "device_transfers"
    __table_args__ = (
        Index("uq_device_transfers_code", "code_hash", unique=True),
        Index(
            "uq_device_transfers_open",
            "device_id",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND cancelled_at IS NULL"),
        ),
    )

    device_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), _fk("devices.id"), nullable=False
    )
    owner_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    code_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
