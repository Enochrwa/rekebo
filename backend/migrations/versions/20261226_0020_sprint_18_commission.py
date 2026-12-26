"""sprint 18: commission on releases, its terms, challenges and give-backs (expand only)

Revision ID: 0020
Revises: 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = ("commission_terms", "commission_reviews", "commission_rebates")


def _when(name: str, *, null: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.DateTime(timezone=True), nullable=null)


def _ref(column: str, target: str, *, null: bool = False) -> sa.Column:  # type: ignore[type-arg]
    ondelete = "SET NULL" if null else "RESTRICT"
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(f"{target}.id", ondelete=ondelete), nullable=null
    )


def upgrade() -> None:
    op.add_column(
        "deposits", sa.Column("commission_bps", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("deposits", sa.Column("commission_basis", sa.String(32)))
    op.create_check_constraint(
        op.f("ck_deposits_commission"), "deposits", "commission_bps BETWEEN 0 AND 1000"
    )
    op.add_column(
        "money_transfers",
        sa.Column("commission", sa.BigInteger(), nullable=False, server_default="0"),
    )
    op.create_check_constraint(
        op.f("ck_money_transfers_commission"),
        "money_transfers",
        "commission >= 0 AND commission <= amount AND (kind = 'release' OR commission = 0)",
    )
    # What the shop was told when the deposit was asked for can never be changed afterwards.
    op.execute(
        """
        CREATE FUNCTION deposits_commission_frozen() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF NEW.commission_bps IS DISTINCT FROM OLD.commission_bps
             OR NEW.commission_basis IS DISTINCT FROM OLD.commission_basis THEN
            RAISE EXCEPTION 'the commission terms of a deposit are frozen';
          END IF;
          RETURN NEW;
        END $$
        """
    )
    op.execute(
        "CREATE TRIGGER deposits_commission_frozen BEFORE UPDATE ON deposits "
        "FOR EACH ROW EXECUTE FUNCTION deposits_commission_frozen()"
    )
    op.create_table(
        "commission_terms",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        sa.Column("version", sa.String(10), nullable=False),
        sa.Column("rate_bps", sa.Integer(), nullable=False),
        _ref("accepted_by", "users", null=True),
        _when("accepted_at"),
        sa.UniqueConstraint("business_id", "version", "rate_bps", name="uq_commission_terms"),
    )
    op.create_table(
        "commission_reviews",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("ticket_id", "tickets"),
        sa.Column("reason", sa.String(20), nullable=False),
        sa.Column("note", sa.String(300), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        _ref("opened_by", "users", null=True),
        _when("created_at"),
        _ref("decided_by", "users", null=True),
        _when("decided_at", null=True),
        sa.Column("decision_note", sa.String(300)),
        sa.UniqueConstraint("ticket_id", name="uq_commission_reviews_ticket"),
        sa.CheckConstraint(
            "status IN ('open','upheld','rejected')", name="ck_commission_reviews_status"
        ),
    )
    op.create_table(
        "commission_rebates",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("review_id", "commission_reviews"),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("provider_ref", sa.String(40), nullable=False),
        _ref("recorded_by", "users", null=True),
        _when("created_at"),
        sa.UniqueConstraint("provider_ref", name="uq_commission_rebates_ref"),
        sa.CheckConstraint("amount > 0", name="ck_commission_rebates_amount"),
    )
    for table in TABLES:
        op.create_index(f"ix_{table}_business", table, ["business_id"])
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(
            f"CREATE POLICY {table}_tenant_read ON {table} FOR SELECT "
            "USING (business_id = app_business_id())"
        )
        op.execute(
            f"CREATE POLICY {table}_tenant_no_write ON {table} FOR UPDATE "
            f"USING (business_id = app_business_id()) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE DELETE, TRUNCATE ON {table} FROM rekebo_app")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DROP TRIGGER deposits_commission_frozen ON deposits")
    op.execute("DROP FUNCTION deposits_commission_frozen()")
    op.drop_constraint(op.f("ck_money_transfers_commission"), "money_transfers")
    op.drop_column("money_transfers", "commission")
    op.drop_constraint(op.f("ck_deposits_commission"), "deposits")
    op.drop_column("deposits", "commission_basis")
    op.drop_column("deposits", "commission_bps")
