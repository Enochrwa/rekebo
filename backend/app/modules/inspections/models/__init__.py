"""Cheki tables (Sprint 22, ADR-0041): independent inspectors, versioned checklists, jobs,
immutable reports, complaints, audits and what inspectors paid Rekebo."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

UUIDType = PG_UUID(as_uuid=True)
TZ = DateTime(timezone=True)


def _fk(target: str, ondelete: str = "CASCADE") -> ForeignKey:
    return ForeignKey(f"{target}.id", ondelete=ondelete)


class Inspector(IdMixin, TimestampMixin, Base):
    __tablename__ = "inspectors"

    user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", "SET NULL"))
    public_code: Mapped[str] = mapped_column(String(12))
    display_name: Mapped[str] = mapped_column(String(80))
    contact_phone: Mapped[str | None] = mapped_column(String(16))
    bio: Mapped[str] = mapped_column(String(600), server_default="")
    experience_years: Mapped[int] = mapped_column(Integer)
    district_id: Mapped[UUID] = mapped_column(UUIDType, _fk("admin_areas", "RESTRICT"))
    category_ids: Mapped[list[UUID]] = mapped_column(ARRAY(UUIDType))
    status: Mapped[str] = mapped_column(String(10), server_default="applied")
    status_note: Mapped[str] = mapped_column(String(300), server_default="")
    accepting: Mapped[bool] = mapped_column(Boolean, server_default="true")
    conduct_version: Mapped[int] = mapped_column(Integer)
    conduct_accepted_at: Mapped[datetime] = mapped_column(TZ)
    approved_at: Mapped[datetime | None] = mapped_column(TZ)
    certified_until: Mapped[datetime | None] = mapped_column(TZ)
    decided_by_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", "SET NULL"))


class Checklist(IdMixin, Base):
    __tablename__ = "inspection_checklists"

    kind: Mapped[str] = mapped_column(String(10))
    version: Mapped[int] = mapped_column(Integer)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class Inspection(IdMixin, TimestampMixin, Base):
    __tablename__ = "inspections"

    requester_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", "SET NULL"))
    subject: Mapped[str] = mapped_column(String(8))
    listing_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("device_listings", "SET NULL"))
    device_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("devices", "SET NULL"))
    subject_fingerprint: Mapped[str] = mapped_column(String(64))
    category_id: Mapped[UUID] = mapped_column(UUIDType, _fk("categories", "RESTRICT"))
    district_id: Mapped[UUID] = mapped_column(UUIDType, _fk("admin_areas", "RESTRICT"))
    title: Mapped[str] = mapped_column(String(120))
    note: Mapped[str] = mapped_column(String(300), server_default="")
    contact_phone: Mapped[str | None] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(10), server_default="requested")
    inspector_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("inspectors", "SET NULL"))
    checklist_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspection_checklists", "RESTRICT"))
    fee: Mapped[int] = mapped_column(BigInteger)
    platform_fee: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), server_default="RWF")
    payment_method: Mapped[str | None] = mapped_column(String(5))
    payment_ref: Mapped[str | None] = mapped_column(String(40))
    expires_at: Mapped[datetime] = mapped_column(TZ)
    accepted_at: Mapped[datetime | None] = mapped_column(TZ)
    completed_at: Mapped[datetime | None] = mapped_column(TZ)


class Report(IdMixin, Base):
    """Insert-only (database trigger)."""

    __tablename__ = "inspection_reports"

    inspection_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspections"))
    inspector_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspectors", "RESTRICT"))
    public_code: Mapped[str] = mapped_column(String(12))
    answers: Mapped[dict[str, str]] = mapped_column(JSONB)
    identity_match: Mapped[bool] = mapped_column(Boolean)
    grade: Mapped[str] = mapped_column(String(1))
    result: Mapped[str] = mapped_column(String(10))
    summary: Mapped[str] = mapped_column(String(600), server_default="")
    sha256: Mapped[bytes] = mapped_column(LargeBinary)
    photo_media_ids: Mapped[list[UUID]] = mapped_column(ARRAY(UUIDType), server_default="{}")
    created_at: Mapped[datetime] = mapped_column(TZ)


class Complaint(IdMixin, TimestampMixin, Base):
    __tablename__ = "inspection_complaints"

    inspection_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspections"))
    reason: Mapped[str] = mapped_column(String(12))
    detail: Mapped[str] = mapped_column(String(600), server_default="")
    status: Mapped[str] = mapped_column(String(10), server_default="open")
    decision_note: Mapped[str] = mapped_column(String(300), server_default="")
    decided_by_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", "SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(TZ)


class Audit(IdMixin, Base):
    __tablename__ = "inspector_audits"

    inspector_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspectors"))
    inspection_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspections"))
    verdict: Mapped[str] = mapped_column(String(6))
    note: Mapped[str] = mapped_column(String(300), server_default="")
    auditor_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", "SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TZ)


class Remittance(IdMixin, Base):
    __tablename__ = "cheki_remittances"

    inspector_id: Mapped[UUID] = mapped_column(UUIDType, _fk("inspectors", "RESTRICT"))
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3))
    reference: Mapped[str] = mapped_column(String(40))
    recorded_by_user_id: Mapped[UUID | None] = mapped_column(UUIDType, _fk("users", "SET NULL"))
    created_at: Mapped[datetime] = mapped_column(TZ)
