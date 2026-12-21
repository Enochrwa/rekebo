"""sprint 11: staff multi-factor sign-in (TOTP + recovery codes), session MFA stamp

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-21 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NOW = sa.text("now()")


def upgrade() -> None:
    op.add_column(
        "sessions", sa.Column("mfa_verified_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_table(
        "mfa_factors",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False, server_default="totp"),
        sa.Column("secret_enc", sa.LargeBinary(), nullable=False),
        sa.Column("key_id", sa.String(length=32), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_step", sa.BigInteger(), nullable=False, server_default="-1"),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.CheckConstraint("kind IN ('totp')", name=op.f("ck_mfa_factors_kind")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_mfa_factors_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mfa_factors")),
    )
    op.create_index("uq_mfa_factors_user", "mfa_factors", ["user_id"], unique=True)

    op.create_table(
        "mfa_recovery_codes",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_mfa_recovery_codes_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mfa_recovery_codes")),
    )
    op.create_index("ix_mfa_recovery_user", "mfa_recovery_codes", ["user_id"])

    # Second-factor material belongs to one person and is touched only while that person is the
    # request's user (or by the system role for erasure / an admin-run reset).
    for table in ("mfa_factors", "mfa_recovery_codes"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            "USING (app_has_role('system')) WITH CHECK (app_has_role('system'))"
        )
        op.execute(
            f"CREATE POLICY {table}_owner ON {table} FOR ALL "
            "USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id())"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")


def downgrade() -> None:
    op.drop_index("ix_mfa_recovery_user", table_name="mfa_recovery_codes")
    op.drop_table("mfa_recovery_codes")
    op.drop_index("uq_mfa_factors_user", table_name="mfa_factors")
    op.drop_table("mfa_factors")
    op.drop_column("sessions", "mfa_verified_at")
