"""sprint 16: payment intents and provider callbacks (expand only)

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"


def _ts(name: str, *, null: bool = False, now: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=null,
        server_default=sa.text("now()") if now else None,
    )


def _ref(column: str, target: str, *, null: bool = False, ondelete: str = "RESTRICT") -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(f"{target}.id", ondelete=ondelete), nullable=null
    )


def upgrade() -> None:
    op.create_table(
        "payment_intents",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("invoice_id", "invoices"),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(20), nullable=False),
        sa.Column("provider_ref", sa.String(80)),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("received", sa.BigInteger()),
        sa.Column("fee", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="created"),
        sa.Column("failure_code", sa.String(30)),
        sa.Column("review_reason", sa.String(30)),
        sa.Column("resolution", sa.String(10)),
        sa.Column("resolution_ref", sa.String(40)),
        _ref("resolved_by", "users", null=True, ondelete="SET NULL"),
        sa.Column("phone_last4", sa.String(4), nullable=False, server_default=""),
        _ref("initiated_by", "users", null=True, ondelete="SET NULL"),
        _ts("expires_at"),
        _ts("completed_at", null=True),
        _ts("next_check_at", null=True),
        sa.Column("checks", sa.Integer(), nullable=False, server_default="0"),
        _ts("created_at", now=True),
        _ts("updated_at", now=True),
        sa.UniqueConstraint("reference", name="uq_payment_intents_reference"),
        sa.CheckConstraint(
            "status IN ('created','pending','succeeded','failed','expired','review')",
            name="ck_payment_intents_status",
        ),
        sa.CheckConstraint("amount > 0 AND fee >= 0", name="ck_payment_intents_amounts"),
        sa.CheckConstraint(
            "resolution IS NULL OR resolution IN ('applied','refunded')",
            name="ck_payment_intents_resolution",
        ),
    )
    op.create_index("ix_payment_intents_business", "payment_intents", ["business_id", "created_at"])
    op.create_index("ix_payment_intents_status", "payment_intents", ["status", "created_at"])
    # One open attempt per invoice, so a payer is never asked twice for the same money.
    op.create_index(
        "uq_payment_intents_open",
        "payment_intents",
        ["invoice_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('created','pending')"),
    )
    op.create_index(
        "ix_payment_intents_due",
        "payment_intents",
        ["next_check_at"],
        postgresql_where=sa.text("status IN ('created','pending')"),
    )
    op.create_table(
        "payment_provider_events",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("event_id", sa.String(100), nullable=False),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("data", postgresql.JSONB(), nullable=False),
        _ts("received_at"),
        _ts("processed_at", null=True),
        sa.Column("outcome", sa.String(30)),
        sa.UniqueConstraint("provider", "event_id", name="uq_payment_provider_events_once"),
    )

    for table in ("payment_intents", "payment_provider_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
    mine = "business_id = app_business_id()"  # a shop reads its attempts; only the platform writes
    op.execute(
        f"CREATE POLICY payment_intents_tenant_read ON payment_intents FOR SELECT USING ({mine})"
    )
    op.execute(
        "CREATE POLICY payment_intents_tenant_no_write ON payment_intents FOR UPDATE "
        f"USING ({mine}) WITH CHECK ({SYSTEM})"
    )


def downgrade() -> None:
    op.drop_table("payment_provider_events")
    op.drop_table("payment_intents")
