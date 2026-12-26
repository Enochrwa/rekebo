"""sprint 17: deposits on hold, money transfers, reconciliation (expand only)

Revision ID: 0019
Revises: 0018
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = ("deposits", "money_transfers", "reconciliation_runs", "reconciliation_items")


def _ts(name: str, *, null: bool = False, now: bool = False) -> sa.Column:  # type: ignore[type-arg]
    default = sa.text("now()") if now else None
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null, server_default=default)


def _ref(column: str, target: str, *, null: bool = False, ondelete: str = "RESTRICT") -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(f"{target}.id", ondelete=ondelete), nullable=null
    )


def _money(name: str, *, null: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.BigInteger(), nullable=null, server_default=None if null else "0")


def upgrade() -> None:
    op.create_table(
        "deposits",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("ticket_id", "tickets"),
        sa.Column("reference", sa.String(20), nullable=False, unique=True),
        sa.Column("customer_ref", sa.String(80), nullable=False),
        sa.Column("milestone", sa.String(12), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("note", sa.String(140)),
        sa.Column("status", sa.String(10), nullable=False, server_default="requested"),
        _money("funded_amount"),
        _money("released_amount"),
        _money("refunded_amount"),
        _ref("requested_by", "users", null=True, ondelete="SET NULL"),
        _ref("payee_user_id", "users", null=True, ondelete="SET NULL"),
        _ts("funded_at", null=True),
        _ts("release_due_at", null=True),
        sa.Column("stuck", sa.String(30)),
        _ref("settled_dispute_id", "disputes", null=True),
        _ts("expires_at"),
        _ts("created_at", now=True),
        _ts("updated_at", now=True),
        sa.CheckConstraint("milestone IN ('parts','completion')", name="ck_deposits_milestone"),
        sa.CheckConstraint(
            "status IN ('requested','held','closed','cancelled')", name="ck_deposits_status"
        ),
        # The database itself refuses to pay out more than came in.
        sa.CheckConstraint(
            "amount > 0 AND released_amount >= 0 AND refunded_amount >= 0 "
            "AND released_amount + refunded_amount <= funded_amount",
            name="ck_deposits_amounts",
        ),
    )
    op.create_index("ix_deposits_ticket", "deposits", ["ticket_id", "created_at"])
    op.create_index("ix_deposits_business", "deposits", ["business_id", "created_at"])
    op.create_index(
        "uq_deposits_live_milestone",
        "deposits",
        ["ticket_id", "milestone"],
        unique=True,
        postgresql_where=sa.text("status IN ('requested','held')"),
    )
    op.create_table(
        "money_transfers",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("deposit_id", "deposits", null=True),
        _ref("intent_id", "payment_intents", null=True),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("reason", sa.String(12), nullable=False),
        sa.Column("reference", sa.String(20), nullable=False, unique=True),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("provider_ref", sa.String(80)),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        _money("received", null=True),
        _money("fee"),
        sa.Column("status", sa.String(10), nullable=False, server_default="created"),
        sa.Column("failure_code", sa.String(30)),
        sa.Column("phone_last4", sa.String(4), nullable=False, server_default=""),
        _ref("initiated_by", "users", null=True, ondelete="SET NULL"),
        _ts("expires_at"),
        _ts("completed_at", null=True),
        _ts("next_check_at", null=True),
        sa.Column("checks", sa.Integer(), nullable=False, server_default="0"),
        _ts("created_at", now=True),
        _ts("updated_at", now=True),
        sa.CheckConstraint(
            "kind IN ('collect','release','refund')", name="ck_money_transfers_kind"
        ),
        sa.CheckConstraint(
            "status IN ('created','pending','succeeded','failed','expired','review')",
            name="ck_money_transfers_status",
        ),
        sa.CheckConstraint("amount > 0 AND fee >= 0", name="ck_money_transfers_amounts"),
        sa.CheckConstraint(
            "(deposit_id IS NULL) <> (intent_id IS NULL)", name="ck_money_transfers_subject"
        ),
    )
    op.create_index("ix_money_transfers_deposit", "money_transfers", ["deposit_id", "created_at"])
    op.create_index("ix_money_transfers_business", "money_transfers", ["business_id"])
    open_ = "status IN ('created','pending')"
    op.create_index(
        "uq_money_transfers_open_collect",
        "money_transfers",
        ["deposit_id"],
        unique=True,
        postgresql_where=sa.text(f"kind = 'collect' AND {open_}"),
    )
    op.create_index(
        "uq_money_transfers_open_invoice_refund",
        "money_transfers",
        ["intent_id"],
        unique=True,
        postgresql_where=sa.text(open_),
    )
    op.create_index(
        "ix_money_transfers_due",
        "money_transfers",
        ["next_check_at"],
        postgresql_where=sa.text(open_),
    )
    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("provider", sa.String(20), nullable=False),
        sa.Column("period_from", sa.Date(), nullable=False),
        sa.Column("period_to", sa.Date(), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("matched", sa.Integer(), nullable=False),
        sa.Column("issues", sa.Integer(), nullable=False),
        _ref("created_by", "users", null=True, ondelete="SET NULL"),
        _ts("created_at"),
    )
    op.create_table(
        "reconciliation_items",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("run_id", "reconciliation_runs", ondelete="CASCADE"),
        sa.Column("reference", sa.String(40), nullable=False),
        sa.Column("issue", sa.String(24), nullable=False),
        _money("ours", null=True),
        _money("theirs", null=True),
        sa.Column("note", sa.String(200)),
        _ref("resolved_by", "users", null=True, ondelete="SET NULL"),
        _ts("resolved_at", null=True),
    )
    op.create_index("ix_reconciliation_items_run", "reconciliation_items", ["run_id"])

    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
    mine = "business_id = app_business_id()"  # a shop reads its money; only the platform writes
    for table in ("deposits", "money_transfers"):
        op.execute(f"REVOKE DELETE ON {table} FROM rekebo_app")  # money history is never removed
        op.execute(f"CREATE POLICY {table}_tenant_read ON {table} FOR SELECT USING ({mine})")
        op.execute(
            f"CREATE POLICY {table}_tenant_no_write ON {table} FOR UPDATE "
            f"USING ({mine}) WITH CHECK ({SYSTEM})"
        )

    # A guest who signs in takes their case file along: that one column may now be re-keyed.
    op.execute("GRANT UPDATE (customer_ref) ON dispute_events TO rekebo_app")


def downgrade() -> None:
    op.execute("REVOKE UPDATE (customer_ref) ON dispute_events FROM rekebo_app")
    for table in reversed(TABLES):
        op.drop_table(table)
