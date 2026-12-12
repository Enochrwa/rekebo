from datetime import datetime, time
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import (
    CheckConstraint,
    Computed,
    DateTime,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    Time,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin
from app.modules.businesses.reserved_slugs import HARD_RESERVED, RESERVED_PREFIXES

ROLES = ("owner", "manager", "technician", "cashier")
TIERS = ("none", "basic", "verified", "trusted")
BUSINESS_STATUSES = ("active", "suspended", "closed")
INVITATION_STATUSES = ("pending", "accepted", "declined", "revoked")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


_RESERVED_SQL = ", ".join(f"'{s}'" for s in sorted(HARD_RESERVED))
_PREFIX_SQL = " AND ".join(f"slug NOT LIKE '{p}%'" for p in RESERVED_PREFIXES)


class Business(IdMixin, TimestampMixin, Base):
    """Tenant root. `id` plays the role of `business_id` for RLS (see migration 0003)."""

    __tablename__ = "businesses"
    __table_args__ = (
        CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(slug) BETWEEN 3 AND 32 "
            "AND slug !~ '^[0-9]+$'",
            name="slug_format",
        ),
        CheckConstraint(
            f"slug <> ALL (ARRAY[{_RESERVED_SQL}]) AND {_PREFIX_SQL}", name="slug_reserved"
        ),
        CheckConstraint("char_length(name) BETWEEN 2 AND 80", name="name_length"),
        CheckConstraint("char_length(public_code) = 12", name="public_code_length"),
        CheckConstraint(_in("lang", ("rw", "en", "fr", "sw")), name="lang"),
        CheckConstraint(_in("verification_tier", TIERS), name="verification_tier"),
        CheckConstraint(_in("status", BUSINESS_STATUSES), name="status"),
        CheckConstraint("country_code ~ '^[A-Z]{2}$'", name="country_code"),
        CheckConstraint("lat IS NULL OR lat BETWEEN -90 AND 90", name="lat"),
        CheckConstraint("lng IS NULL OR lng BETWEEN -180 AND 180", name="lng"),
        CheckConstraint("(lat IS NULL) = (lng IS NULL)", name="lat_lng_together"),
        CheckConstraint(
            "contact_phone IS NULL OR contact_phone ~ '^\\+[1-9][0-9]{7,14}$'", name="contact_phone"
        ),
        CheckConstraint(
            "whatsapp_phone IS NULL OR whatsapp_phone ~ '^\\+[1-9][0-9]{7,14}$'",
            name="whatsapp_phone",
        ),
        Index("uq_businesses_slug", "slug", unique=True),
        Index("uq_businesses_public_code", "public_code", unique=True),
        Index("ix_businesses_admin_area", "admin_area_id"),
        Index("ix_businesses_created_by", "created_by_user_id"),
        Index("ix_businesses_location", "location", postgresql_using="gist"),
    )

    slug: Mapped[str] = mapped_column(String(32), nullable=False)
    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, server_default="RW")
    admin_area_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("admin_areas.id", ondelete="RESTRICT"), nullable=False
    )
    address_hint: Mapped[str | None] = mapped_column(String(160))
    lat: Mapped[float | None] = mapped_column(Float(53))
    lng: Mapped[float | None] = mapped_column(Float(53))
    location = mapped_column(
        Geography("POINT", srid=4326, spatial_index=False),
        Computed(
            "CASE WHEN lat IS NULL THEN NULL "
            "ELSE ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography END",
            persisted=True,
        ),
    )
    timezone: Mapped[str] = mapped_column(
        String(40), nullable=False, server_default="Africa/Kigali"
    )
    contact_phone: Mapped[str | None] = mapped_column(String(16))
    whatsapp_phone: Mapped[str | None] = mapped_column(String(16))
    verification_tier: Mapped[str] = mapped_column(
        String(10), nullable=False, server_default="none"
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="active")
    plan_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("plans.id", ondelete="RESTRICT"), nullable=False
    )
    logo_media_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL")
    )
    cover_media_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL")
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    # Slug change window (ADR-0019): one free change until the QR kit is first requested or 7 days.
    slug_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qr_kit_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Membership(IdMixin, TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint(_in("role", ROLES), name="role"),
        Index("uq_memberships_business_user", "business_id", "user_id", unique=True),
        Index("ix_memberships_user", "user_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(12), nullable=False)


class Invitation(IdMixin, TimestampMixin, Base):
    """Invite-by-phone (E1). The invitee sees it after signing in with that verified number."""

    __tablename__ = "invitations"
    __table_args__ = (
        CheckConstraint(_in("role", tuple(r for r in ROLES if r != "owner")), name="role"),
        CheckConstraint(_in("status", INVITATION_STATUSES), name="status"),
        Index(
            "uq_invitations_one_pending",
            "business_id",
            "phone_e164",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_invitations_phone", "phone_e164"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    phone_e164: Mapped[str] = mapped_column(String(16), nullable=False)
    role: Mapped[str] = mapped_column(String(12), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="pending")
    invited_by_user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BusinessHour(IdMixin, TimestampMixin, Base):
    """Local opening intervals (several per weekday allowed, e.g. a lunch break). Weekday 0 = Mon.
    A day with no rows is closed. Interpreted in `businesses.timezone`."""

    __tablename__ = "business_hours"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday"),
        CheckConstraint("closes > opens", name="interval"),
        Index("ix_business_hours_business", "business_id", "weekday"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    opens: Mapped[time] = mapped_column(Time, nullable=False)
    closes: Mapped[time] = mapped_column(Time, nullable=False)


class BusinessCategory(IdMixin, TimestampMixin, Base):
    __tablename__ = "business_categories"
    __table_args__ = (
        Index("uq_business_categories_pair", "business_id", "category_id", unique=True),
        Index("ix_business_categories_category", "category_id"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )


class BusinessPhoto(IdMixin, TimestampMixin, Base):
    __tablename__ = "business_photos"
    __table_args__ = (
        Index("uq_business_photos_pair", "business_id", "media_id", unique=True),
        Index("ix_business_photos_business", "business_id", "position"),
    )

    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default="0")


class BusinessSlug(Base):
    """Permanent slug registry (no RLS, never updated or deleted).

    Shop URLs are printed on QR kits, so a slug is claimed forever: even a suspended or closed shop
    keeps its address, and nobody can re-register it. This also lets `slug-check` answer truthfully
    for shops the public cannot see (RLS hides non-active businesses)."""

    __tablename__ = "business_slugs"

    slug: Mapped[str] = mapped_column(String(32), primary_key=True)
    holder_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False
    )
    claimed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )


class ReservedSlugTerm(IdMixin, TimestampMixin, Base):
    """Admin-editable reserved terms (brands, regulators, trust-badge words, abusive words).
    The application role can only read; admins edit through the admin role / admin tool."""

    __tablename__ = "reserved_slug_terms"
    __table_args__ = (
        CheckConstraint("match IN ('exact','prefix','contains')", name="match"),
        CheckConstraint(
            "category IN ('brand','government','trust_badge','abusive','other')", name="category"
        ),
        CheckConstraint("term ~ '^[a-z0-9-]{2,32}$'", name="term"),
        Index("uq_reserved_slug_terms_term_match", "term", "match", unique=True),
    )

    term: Mapped[str] = mapped_column(String(32), nullable=False)
    match: Mapped[str] = mapped_column(String(10), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)


from app.modules.businesses.models.verification import (  # noqa: E402
    AgentOnboarding,
    PremisesCheck,
    QrKit,
    VerificationEvent,
    VerificationRequest,
)

__all_s3__ = (AgentOnboarding, PremisesCheck, QrKit, VerificationEvent, VerificationRequest)
