"""sprint 9 push tokens

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-20 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "push_tokens",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("token", sa.String(length=255), nullable=False),
        sa.Column("platform", sa.String(length=7), nullable=False),
        sa.Column("app_version", sa.String(length=32), nullable=False),
        sa.Column("locale", sa.String(length=2), server_default="rw", nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(length=60), nullable=True),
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
        sa.CheckConstraint("platform IN ('android', 'ios')", name=op.f("ck_push_tokens_platform")),
        sa.CheckConstraint("locale IN ('rw', 'en', 'fr')", name=op.f("ck_push_tokens_locale")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_push_tokens_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_push_tokens")),
    )
    op.create_index("uq_push_tokens_token", "push_tokens", ["token"], unique=True)
    op.create_index("ix_push_tokens_user", "push_tokens", ["user_id", "created_at"])

    # A token belongs to one person's phone: they manage their own; the system role sends.
    op.execute("ALTER TABLE push_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE push_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY push_tokens_system ON push_tokens FOR ALL "
        "USING (app_has_role('system')) WITH CHECK (app_has_role('system'))"
    )
    op.execute(
        "CREATE POLICY push_tokens_owner ON push_tokens FOR ALL "
        "USING (user_id = app_user_id()) WITH CHECK (user_id = app_user_id())"
    )
    op.execute("REVOKE TRUNCATE ON push_tokens FROM rekebo_app")


def downgrade() -> None:
    op.drop_index("ix_push_tokens_user", table_name="push_tokens")
    op.drop_index("uq_push_tokens_token", table_name="push_tokens")
    op.drop_table("push_tokens")
