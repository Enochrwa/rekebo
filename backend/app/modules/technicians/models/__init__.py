"""Technician Passport (S8-02): a portable record owned by the technician, not by a shop.

The profile belongs to a *user*. Jobs are never copied into it: they are counted from the repair
tickets the person was assigned to (`tickets.technician_user_id`), so the record follows the
person from one shop to the next and nobody can type a job into it. Credentials are what the
person says (`reported`) until a moderator has seen the evidence (`verified`). Shops may endorse a
technician who works for them; an endorsement belongs to the shop and is withdrawn by the shop.

Nothing here names a customer, a phone number or an amount.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

VISIBILITIES = ("hidden", "public")
CREDENTIAL_KINDS = ("certificate", "training", "apprenticeship", "award")
CREDENTIAL_STATUSES = ("reported", "verified", "rejected")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class TechnicianProfile(IdMixin, TimestampMixin, Base):
    __tablename__ = "technician_profiles"
    __table_args__ = (
        CheckConstraint(_in("visibility", VISIBILITIES), name="visibility"),
        CheckConstraint("char_length(display_name) BETWEEN 2 AND 80", name="display_name"),
        CheckConstraint("headline IS NULL OR char_length(headline) <= 120", name="headline"),
        CheckConstraint("bio IS NULL OR char_length(bio) <= 600", name="bio"),
        CheckConstraint("cardinality(skill_category_ids) <= 12", name="skills_count"),
        CheckConstraint("cardinality(languages) <= 4", name="languages_count"),
        CheckConstraint(
            "started_year IS NULL OR started_year BETWEEN 1970 AND 2100", name="started_year"
        ),
        Index("uq_technician_profiles_user", "user_id", unique=True),
        Index("uq_technician_profiles_code", "public_code", unique=True),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    public_code: Mapped[str] = mapped_column(String(12), nullable=False)
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    headline: Mapped[str | None] = mapped_column(String(120))
    bio: Mapped[str | None] = mapped_column(Text)
    skill_category_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    languages: Mapped[list[str]] = mapped_column(
        ARRAY(String(2)), nullable=False, server_default=text("'{}'::varchar[]")
    )
    started_year: Mapped[int | None] = mapped_column(SmallInteger)
    visibility: Mapped[str] = mapped_column(String(8), nullable=False, server_default="hidden")
    show_shops: Mapped[bool] = mapped_column(nullable=False, server_default="false")


class TechnicianCredential(IdMixin, TimestampMixin, Base):
    __tablename__ = "technician_credentials"
    __table_args__ = (
        CheckConstraint(_in("kind", CREDENTIAL_KINDS), name="kind"),
        CheckConstraint(_in("status", CREDENTIAL_STATUSES), name="status"),
        CheckConstraint("char_length(title) BETWEEN 2 AND 120", name="title"),
        CheckConstraint("issuer IS NULL OR char_length(issuer) <= 120", name="issuer"),
        CheckConstraint("year IS NULL OR year BETWEEN 1970 AND 2100", name="year"),
        CheckConstraint("review_note IS NULL OR char_length(review_note) <= 200", name="note"),
        Index("ix_technician_credentials_profile", "profile_id", "created_at"),
        Index("ix_technician_credentials_queue", "status", "created_at"),
    )

    profile_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("technician_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(14), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    issuer: Mapped[str | None] = mapped_column(String(120))
    year: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(String(10), nullable=False, server_default="reported")
    review_note: Mapped[str | None] = mapped_column(String(200))
    reviewed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TechnicianEndorsement(IdMixin, TimestampMixin, Base):
    """A shop vouches that the person works (or worked) for it as a technician."""

    __tablename__ = "technician_endorsements"
    __table_args__ = (
        Index(
            "uq_technician_endorsements_live",
            "profile_id",
            "business_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL"),
        ),
        Index("ix_technician_endorsements_business", "business_id", "created_at"),
    )

    profile_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("technician_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    business_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    endorsed_by_user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
