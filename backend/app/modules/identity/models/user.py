from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin

LANGS = ("rw", "en", "fr", "sw")
USER_STATUSES = ("active", "suspended", "deleted")
IDENTIFIER_KINDS = ("phone", "whatsapp", "email")
PLATFORM_ROLES = ("agent", "moderator", "admin")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(_in("lang", LANGS), name="lang"),
        CheckConstraint(_in("status", USER_STATUSES), name="status"),
        CheckConstraint("country_code ~ '^[A-Z]{2}$'", name="country_code"),
    )

    display_name: Mapped[str | None] = mapped_column(String(80))
    lang: Mapped[str] = mapped_column(String(2), nullable=False, server_default="rw")
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, server_default="RW")
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="active")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserIdentifier(IdMixin, TimestampMixin, Base):
    """Phone / WhatsApp / email addresses of a user. Shared phones never share a login."""

    __tablename__ = "user_identifiers"
    __table_args__ = (
        CheckConstraint(_in("kind", IDENTIFIER_KINDS), name="kind"),
        # One owner per identifier value.
        Index("uq_user_identifiers_kind_value", "kind", "value_normalised", unique=True),
        Index(
            "uq_user_identifiers_one_primary",
            "user_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    value_normalised: Mapped[str] = mapped_column(Text, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")


class PlatformRole(IdMixin, TimestampMixin, Base):
    """`roles_platform`: agent / moderator / admin. Business roles live in memberships (S2)."""

    __tablename__ = "roles_platform"
    __table_args__ = (
        CheckConstraint(_in("role", PLATFORM_ROLES), name="role"),
        Index("uq_roles_platform_user_role", "user_id", "role", unique=True),
    )

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    granted_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
