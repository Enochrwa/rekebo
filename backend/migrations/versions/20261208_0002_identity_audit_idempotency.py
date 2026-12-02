"""Sprint 1: identity (users, identifiers, OTP, sessions, consents), audit log, idempotency keys.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from app.db.uuid7 import uuid7
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("actor_type", sa.String(length=8), server_default="user", nullable=False),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("ip_hash", sa.String(length=32), nullable=True),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.CheckConstraint(
            "actor_type IN ('user','system','agent','admin')", name=op.f("ck_audit_log_actor_type")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    op.create_index("ix_audit_log_actor", "audit_log", ["actor_user_id", "at"], unique=False)
    op.create_index("ix_audit_log_at", "audit_log", ["at"], unique=False)
    op.create_index(
        "ix_audit_log_entity", "audit_log", ["entity_type", "entity_id", "at"], unique=False
    )
    op.create_table(
        "idempotency_keys",
        sa.Column("principal", sa.String(length=80), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("status_code", sa.SmallInteger(), nullable=True),
        sa.Column("response", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now() + interval '24 hours'"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("principal", "key", name=op.f("pk_idempotency_keys")),
    )
    op.create_table(
        "otp_challenges",
        sa.Column("identifier", sa.Text(), nullable=False),
        sa.Column("purpose", sa.String(length=16), server_default="login", nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default="0", nullable=False),
        sa.Column("max_attempts", sa.SmallInteger(), server_default="5", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_hash", sa.String(length=32), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "channel IN ('whatsapp', 'sms', 'console')", name=op.f("ck_otp_challenges_channel")
        ),
        sa.CheckConstraint("purpose IN ('login')", name=op.f("ck_otp_challenges_purpose")),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_otp_challenges_attempts")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_otp_challenges")),
    )
    op.create_index(
        "ix_otp_challenges_channel_created",
        "otp_challenges",
        ["channel", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_otp_challenges_identifier_created",
        "otp_challenges",
        ["identifier", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_otp_challenges_ip_created", "otp_challenges", ["ip_hash", "created_at"], unique=False
    )
    op.create_table(
        "privacy_notice_versions",
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("required", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "effective_from",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("text_sha256", sa.String(length=64), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_privacy_notice_versions")),
    )
    op.create_index(
        "uq_privacy_notice_versions_purpose_version",
        "privacy_notice_versions",
        ["purpose", "version"],
        unique=True,
    )
    op.create_table(
        "users",
        sa.Column("display_name", sa.String(length=80), nullable=True),
        sa.Column("lang", sa.String(length=2), server_default="rw", nullable=False),
        sa.Column("country_code", sa.String(length=2), server_default="RW", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="active", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("country_code ~ '^[A-Z]{2}$'", name=op.f("ck_users_country_code")),
        sa.CheckConstraint("lang IN ('rw', 'en', 'fr', 'sw')", name=op.f("ck_users_lang")),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'deleted')", name=op.f("ck_users_status")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_table(
        "consents",
        sa.Column("subject_user_id", sa.UUID(), nullable=False),
        sa.Column("purpose", sa.String(length=40), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["purpose", "version"],
            ["privacy_notice_versions.purpose", "privacy_notice_versions.version"],
            name="fk_consents_purpose_version_privacy_notice_versions",
        ),
        sa.ForeignKeyConstraint(
            ["subject_user_id"],
            ["users.id"],
            name=op.f("fk_consents_subject_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_consents")),
    )
    op.create_index("ix_consents_subject", "consents", ["subject_user_id"], unique=False)
    op.create_index(
        "uq_consents_one_active",
        "consents",
        ["subject_user_id", "purpose"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "roles_platform",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("granted_by", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('agent', 'moderator', 'admin')", name=op.f("ck_roles_platform_role")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_roles_platform_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles_platform")),
    )
    op.create_index(
        "uq_roles_platform_user_role", "roles_platform", ["user_id", "role"], unique=True
    )
    op.create_table(
        "sessions",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("refresh_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("device_label", sa.String(length=80), nullable=True),
        sa.Column("client", sa.String(length=80), nullable=True),
        sa.Column("ip_hash", sa.String(length=32), nullable=True),
        sa.Column("family_created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=16), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "revoked_reason IS NULL OR revoked_reason IN ('logout','user_revoked','reuse_detected','admin','expired')",
            name=op.f("ck_sessions_revoked_reason"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_sessions_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
    )
    op.create_index("ix_sessions_family", "sessions", ["family_id"], unique=False)
    op.create_index("ix_sessions_user_family", "sessions", ["user_id", "family_id"], unique=False)
    op.create_index("uq_sessions_refresh_hash", "sessions", ["refresh_hash"], unique=True)
    op.create_table(
        "user_identifiers",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("value_normalised", sa.Text(), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('phone', 'whatsapp', 'email')", name=op.f("ck_user_identifiers_kind")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_identifiers_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_identifiers")),
    )
    op.create_index(
        op.f("ix_user_identifiers_user_id"), "user_identifiers", ["user_id"], unique=False
    )
    op.create_index(
        "uq_user_identifiers_kind_value",
        "user_identifiers",
        ["kind", "value_normalised"],
        unique=True,
    )
    op.create_index(
        "uq_user_identifiers_one_primary",
        "user_identifiers",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )

    # --- consent purposes (privacy-notice versioning). Text lives in packages/i18n; the hash is
    # filled when the lawyer-approved text is published. `required` purposes gate registration.
    notices = sa.table(
        "privacy_notice_versions",
        sa.column("id", sa.UUID()),
        sa.column("purpose", sa.String()),
        sa.column("version", sa.Integer()),
        sa.column("required", sa.Boolean()),
        sa.column("effective_from", sa.DateTime(timezone=True)),
    )
    effective = datetime(2026, 12, 1, tzinfo=UTC)
    op.bulk_insert(
        notices,
        [
            {"id": uuid7(), "purpose": p, "version": 1, "required": r, "effective_from": effective}
            for p, r in [
                ("terms", True),
                ("privacy", True),
                ("messaging_whatsapp", False),
                ("messaging_sms", False),
                ("marketing", False),
                ("analytics", False),
            ]
        ],
    )

    # --- append-only audit log: even a compromised app role cannot rewrite history.
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON audit_log FROM rekebo_app, rekebo_admin")
    # Consent history is evidence: revocation is an UPDATE of revoked_at, never a DELETE.
    op.execute("REVOKE DELETE, TRUNCATE ON consents FROM rekebo_app")
    # Nobody but the migrator edits the notice catalogue.
    op.execute("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON privacy_notice_versions FROM rekebo_app")


def downgrade() -> None:
    op.drop_index(
        "uq_user_identifiers_one_primary",
        table_name="user_identifiers",
        postgresql_where=sa.text("is_primary"),
    )
    op.drop_index("uq_user_identifiers_kind_value", table_name="user_identifiers")
    op.drop_index(op.f("ix_user_identifiers_user_id"), table_name="user_identifiers")
    op.drop_table("user_identifiers")
    op.drop_index("uq_sessions_refresh_hash", table_name="sessions")
    op.drop_index("ix_sessions_user_family", table_name="sessions")
    op.drop_index("ix_sessions_family", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("uq_roles_platform_user_role", table_name="roles_platform")
    op.drop_table("roles_platform")
    op.drop_index(
        "uq_consents_one_active",
        table_name="consents",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index("ix_consents_subject", table_name="consents")
    op.drop_table("consents")
    op.drop_table("users")
    op.drop_index(
        "uq_privacy_notice_versions_purpose_version", table_name="privacy_notice_versions"
    )
    op.drop_table("privacy_notice_versions")
    op.drop_index("ix_otp_challenges_ip_created", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_identifier_created", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_channel_created", table_name="otp_challenges")
    op.drop_table("otp_challenges")
    op.drop_table("idempotency_keys")
    op.drop_index("ix_audit_log_entity", table_name="audit_log")
    op.drop_index("ix_audit_log_at", table_name="audit_log")
    op.drop_index("ix_audit_log_actor", table_name="audit_log")
    op.drop_table("audit_log")
