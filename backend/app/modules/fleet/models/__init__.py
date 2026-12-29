"""Fleet tables (Sprint 21, ADR-0040): institutions, their people, their devices and the group
quotes they ask shops for. An organisation is the institution side; a business is the provider
side. Who holds a device stays in `device_ownerships` (`o:<organisation id>`)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

UUIDType = PG_UUID(as_uuid=True)

KINDS = ("school", "clinic", "ngo", "office")
ROLES = ("admin", "manager", "viewer")
INVITATION_STATUSES = ("pending", "accepted", "declined", "revoked")
REQUEST_STATUSES = ("open", "awarded", "completed", "cancelled", "expired")
LINE_STATUSES = ("pending", "done", "unrepairable", "confirmed", "cancelled")
QUOTE_STATUSES = ("offered", "accepted", "declined", "withdrawn")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


def _fk(target: str, *, ondelete: str = "CASCADE", nullable: bool = False) -> Mapped[UUID]:
    return mapped_column(UUIDType, ForeignKey(target, ondelete=ondelete), nullable=nullable)


class Organization(IdMixin, TimestampMixin, Base):
    __tablename__ = "organizations"
    __table_args__ = (
        CheckConstraint(_in("kind", KINDS), name="kind"),
        CheckConstraint(_in("status", ("active", "closed")), name="status"),
        CheckConstraint("device_limit BETWEEN 1 AND 5000", name="device_limit"),
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="RW")
    district_id: Mapped[UUID] = _fk("admin_areas.id", ondelete="RESTRICT")
    contact_phone: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="active")
    device_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_user_id: Mapped[UUID | None] = _fk("users.id", ondelete="SET NULL", nullable=True)
    created_by_user_id: Mapped[UUID | None] = _fk("users.id", ondelete="SET NULL", nullable=True)


class OrganizationMember(IdMixin, TimestampMixin, Base):
    __tablename__ = "organization_members"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="role"),
        UniqueConstraint("organization_id", "user_id", name="uq_organization_members_person"),
        Index("ix_organization_members_user", "user_id"),
    )

    organization_id: Mapped[UUID] = _fk("organizations.id")
    user_id: Mapped[UUID] = _fk("users.id")
    role: Mapped[str] = mapped_column(String(10), nullable=False)


class OrganizationInvitation(IdMixin, TimestampMixin, Base):
    __tablename__ = "organization_invitations"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="role"),
        CheckConstraint(_in("status", INVITATION_STATUSES), name="status"),
        Index(
            "uq_organization_invitations_pending",
            "organization_id",
            "phone_e164",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_organization_invitations_phone", "phone_e164"),
    )

    organization_id: Mapped[UUID] = _fk("organizations.id")
    phone_e164: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending")
    invited_by_user_id: Mapped[UUID | None] = _fk("users.id", ondelete="SET NULL", nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Department(IdMixin, TimestampMixin, Base):
    __tablename__ = "organization_departments"
    __table_args__ = (
        Index(
            "uq_organization_departments_name",
            "organization_id",
            text("lower(name)"),
            unique=True,
        ),
    )

    organization_id: Mapped[UUID] = _fk("organizations.id")
    name: Mapped[str] = mapped_column(String(60), nullable=False)


class FleetDevice(IdMixin, TimestampMixin, Base):
    """What an organisation writes down about a device it holds. Ownership is not stored here."""

    __tablename__ = "fleet_devices"
    __table_args__ = (
        UniqueConstraint("organization_id", "device_id", name="uq_fleet_devices_device"),
        Index(
            "uq_fleet_devices_tag",
            "organization_id",
            text("lower(asset_tag)"),
            unique=True,
            postgresql_where=text("asset_tag IS NOT NULL"),
        ),
    )

    organization_id: Mapped[UUID] = _fk("organizations.id")
    device_id: Mapped[UUID] = _fk("devices.id")
    department_id: Mapped[UUID | None] = _fk(
        "organization_departments.id", ondelete="SET NULL", nullable=True
    )
    asset_tag: Mapped[str | None] = mapped_column(String(40))
    custodian: Mapped[str | None] = mapped_column(String(60))


class FleetRequest(IdMixin, TimestampMixin, Base):
    """One group quote request: several devices, one winning shop."""

    __tablename__ = "fleet_requests"
    __table_args__ = (
        CheckConstraint(_in("status", REQUEST_STATUSES), name="status"),
        Index("ix_fleet_requests_org", "organization_id", "id"),
        Index("ix_fleet_requests_board", "status", "district_id", "id"),
    )

    organization_id: Mapped[UUID] = _fk("organizations.id")
    district_id: Mapped[UUID] = _fk("admin_areas.id", ondelete="RESTRICT")
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="open")
    accepted_quote_id: Mapped[UUID | None] = mapped_column(UUIDType)
    created_by_user_id: Mapped[UUID | None] = _fk("users.id", ondelete="SET NULL", nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    awarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FleetLine(IdMixin, TimestampMixin, Base):
    __tablename__ = "fleet_request_lines"
    __table_args__ = (
        CheckConstraint(_in("status", LINE_STATUSES), name="status"),
        UniqueConstraint("request_id", "device_id", name="uq_fleet_request_lines_device"),
        Index("ix_fleet_request_lines_device", "device_id", "status"),
    )

    request_id: Mapped[UUID] = _fk("fleet_requests.id")
    device_id: Mapped[UUID] = _fk("devices.id")
    department_id: Mapped[UUID | None] = _fk(
        "organization_departments.id", ondelete="SET NULL", nullable=True
    )
    category_id: Mapped[UUID] = _fk("categories.id", ondelete="RESTRICT")
    problem: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="pending")
    shop_note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # False when nobody answered and the work was closed for them.
    confirmed_by_org: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class FleetQuote(IdMixin, TimestampMixin, Base):
    __tablename__ = "fleet_quotes"
    __table_args__ = (
        CheckConstraint(_in("status", QUOTE_STATUSES), name="status"),
        CheckConstraint("total > 0", name="total"),
        CheckConstraint("days BETWEEN 1 AND 90", name="days"),
        CheckConstraint("warranty_days BETWEEN 0 AND 730", name="warranty_days"),
        UniqueConstraint("request_id", "business_id", name="uq_fleet_quotes_shop"),
        Index("ix_fleet_quotes_business", "business_id", "id"),
    )

    business_id: Mapped[UUID] = _fk("businesses.id", ondelete="RESTRICT")
    request_id: Mapped[UUID] = _fk("fleet_requests.id")
    total: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RWF")
    note: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    days: Mapped[int] = mapped_column(Integer, nullable=False)
    warranty_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="offered")
    created_by_user_id: Mapped[UUID | None] = _fk("users.id", ondelete="SET NULL", nullable=True)


class FleetQuoteLine(IdMixin, Base):
    """A price per device. No amount means the shop will not take that one on."""

    __tablename__ = "fleet_quote_lines"
    __table_args__ = (
        CheckConstraint("amount IS NULL OR amount > 0", name="amount"),
        UniqueConstraint("quote_id", "line_id", name="uq_fleet_quote_lines_line"),
    )

    quote_id: Mapped[UUID] = _fk("fleet_quotes.id")
    line_id: Mapped[UUID] = _fk("fleet_request_lines.id")
    amount: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


__all__ = [
    "Department",
    "FleetDevice",
    "FleetLine",
    "FleetQuote",
    "FleetQuoteLine",
    "FleetRequest",
    "Organization",
    "OrganizationInvitation",
    "OrganizationMember",
]
