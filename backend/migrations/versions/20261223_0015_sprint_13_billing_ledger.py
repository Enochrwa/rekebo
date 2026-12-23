"""sprint 13: subscriptions, manual mobile-money invoices, guarantee, ledger (expand only)

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from app.db.uuid7 import uuid7
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TENANT_TABLES = ("billing_accounts", "subscriptions", "invoices", "proof_windows")


def _id() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("id", sa.UUID(), primary_key=True)


def _ts(name: str, *, null: bool = False, now: bool = False) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=null,
        server_default=sa.text("now()") if now else None,
    )


def _stamps() -> tuple[sa.Column, sa.Column]:  # type: ignore[type-arg]
    return _ts("created_at", now=True), _ts("updated_at", now=True)


def _ref(column: str, target: str, *, null: bool = False, ondelete: str = "RESTRICT") -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(f"{target}.id", ondelete=ondelete), nullable=null
    )


def upgrade() -> None:
    op.create_table(
        "billing_settings",
        _id(),
        sa.Column("unlock_enquiries", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("monthly_guarantee", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("invoice_due_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("grace_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("momo_pay_code", sa.String(20), nullable=False, server_default=""),
        sa.Column("momo_account_name", sa.String(80), nullable=False, server_default=""),
        *_stamps(),
        sa.CheckConstraint(
            "unlock_enquiries BETWEEN 0 AND 100 AND monthly_guarantee BETWEEN 0 AND 100 "
            "AND invoice_due_days BETWEEN 1 AND 60 AND grace_days BETWEEN 0 AND 60",
            name="ck_billing_settings_ranges",
        ),
    )
    op.create_table(
        "billing_accounts",
        _id(),
        _ref("business_id", "businesses"),
        _ts("proof_unlocked_at", null=True),
        _ts("pilot_ends_at", null=True),
        *_stamps(),
        sa.UniqueConstraint("business_id", name="uq_billing_accounts_business"),
    )
    op.create_table(
        "subscriptions",
        _id(),
        _ref("business_id", "businesses"),
        _ref("plan_id", "plans"),
        sa.Column("status", sa.String(10), nullable=False),
        _ts("period_start"),
        _ts("period_end"),
        sa.Column("cancel_at_period_end", sa.Boolean(), nullable=False, server_default="false"),
        *_stamps(),
        sa.UniqueConstraint("business_id", name="uq_subscriptions_business"),
        sa.CheckConstraint(
            "status IN ('active','past_due','ended')", name="ck_subscriptions_status"
        ),
        sa.CheckConstraint("period_end > period_start", name="ck_subscriptions_period"),
    )
    op.create_table(
        "invoices",
        _id(),
        _ref("business_id", "businesses"),
        _ref("plan_id", "plans"),
        sa.Column("reference", sa.String(16), nullable=False),
        sa.Column("months", sa.Integer(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        _ts("due_at"),
        sa.Column("momo_txn_id", sa.String(40)),
        _ts("submitted_at", null=True),
        _ts("paid_at", null=True),
        _ref("decided_by", "users", null=True, ondelete="SET NULL"),
        sa.Column("reject_reason", sa.String(20)),
        *_stamps(),
        sa.UniqueConstraint("reference", name="uq_invoices_reference"),
        sa.CheckConstraint("months IN (1, 3, 12)", name="ck_invoices_months"),
        sa.CheckConstraint("amount > 0", name="ck_invoices_amount"),
        sa.CheckConstraint(
            "status IN ('open','submitted','paid','void')", name="ck_invoices_status"
        ),
    )
    op.create_index("ix_invoices_business", "invoices", ["business_id", "created_at"])
    # One unpaid invoice per shop, and one mobile-money transaction pays one invoice.
    op.create_index(
        "uq_invoices_one_unpaid",
        "invoices",
        ["business_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('open','submitted')"),
    )
    op.create_index(
        "uq_invoices_momo_txn",
        "invoices",
        ["momo_txn_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('submitted','paid')"),
    )
    op.create_table(
        "proof_windows",
        _id(),
        _ref("business_id", "businesses"),
        _ref("invoice_id", "invoices"),
        _ts("starts_at"),
        _ts("ends_at"),
        sa.Column("target", sa.Integer(), nullable=False),
        sa.Column("enquiries", sa.Integer()),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        *_stamps(),
        sa.UniqueConstraint("invoice_id", "starts_at", name="uq_proof_windows_invoice"),
        sa.CheckConstraint(
            "status IN ('pending','met','credited')", name="ck_proof_windows_status"
        ),
    )
    op.create_index("ix_proof_windows_due", "proof_windows", ["status", "ends_at"])
    op.create_table(
        "ledger_accounts",
        _id(),
        sa.Column("owner_type", sa.String(10), nullable=False),
        sa.Column("owner_id", sa.UUID()),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "kind IN ('asset','liability','revenue','expense','clearing')",
            name="ck_ledger_accounts_kind",
        ),
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_ledger_accounts_owner ON ledger_accounts "
        "(owner_type, coalesce(owner_id, '00000000-0000-0000-0000-000000000000'::uuid), code, currency)"
    )
    op.create_table(
        "ledger_entries",
        _id(),
        sa.Column("txn_id", sa.UUID(), nullable=False),
        _ref("account_id", "ledger_accounts"),
        sa.Column("direction", sa.String(6), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("ref_type", sa.String(20), nullable=False),
        sa.Column("ref_id", sa.UUID(), nullable=False),
        _ts("at"),
        sa.CheckConstraint("direction IN ('debit','credit')", name="ck_ledger_entries_direction"),
        sa.CheckConstraint("amount > 0", name="ck_ledger_entries_amount"),
        sa.UniqueConstraint(
            "ref_type", "ref_id", "account_id", "direction", name="uq_ledger_entries_once"
        ),
    )
    op.create_index("ix_ledger_entries_txn", "ledger_entries", ["txn_id"])

    # Every transaction balances per currency (checked at commit), and entries never change.
    op.execute(
        """
        CREATE FUNCTION rk_ledger_balanced() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF EXISTS (SELECT 1 FROM ledger_entries WHERE txn_id = NEW.txn_id GROUP BY currency
                     HAVING sum(CASE direction WHEN 'debit' THEN amount ELSE -amount END) <> 0)
          THEN RAISE EXCEPTION 'ledger transaction % does not balance', NEW.txn_id
               USING ERRCODE = 'check_violation';
          END IF;
          RETURN NULL;
        END $$
        """
    )
    op.execute(
        "CREATE CONSTRAINT TRIGGER ledger_entries_balanced AFTER INSERT ON ledger_entries "
        "DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION rk_ledger_balanced()"
    )
    op.execute(
        "CREATE FUNCTION rk_ledger_append_only() RETURNS trigger LANGUAGE plpgsql AS "
        "$$ BEGIN RAISE EXCEPTION 'ledger entries are append-only'; END $$"
    )
    op.execute(
        "CREATE TRIGGER ledger_entries_frozen BEFORE UPDATE OR DELETE ON ledger_entries "
        "FOR EACH ROW EXECUTE FUNCTION rk_ledger_append_only()"
    )

    for table in (*TENANT_TABLES, "ledger_accounts", "ledger_entries"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
    for table in TENANT_TABLES:  # a shop reads its own billing; only the platform writes it
        mine = "business_id = app_business_id()"
        op.execute(f"CREATE POLICY {table}_tenant_read ON {table} FOR SELECT USING ({mine})")
        op.execute(
            f"CREATE POLICY {table}_tenant_no_write ON {table} FOR UPDATE "
            f"USING ({mine}) WITH CHECK ({SYSTEM})"
        )
    op.execute("REVOKE UPDATE, DELETE ON ledger_entries FROM rekebo_app")

    # The app role still cannot write the plan catalogue. Price and availability change only
    # through this one function, and only from trusted server code (the system context).
    op.execute(
        """
        CREATE FUNCTION rk_set_plan_offer(p_code text, p_price bigint, p_active boolean)
        RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
        BEGIN
          IF NOT app_has_role('system') THEN
            RAISE EXCEPTION 'permission denied' USING ERRCODE = 'insufficient_privilege';
          END IF;
          UPDATE plans SET price = p_price, is_active = p_active, updated_at = now()
          WHERE code = p_code AND code NOT IN ('free', 'pilot');
        END $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION rk_set_plan_offer(text, bigint, boolean) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION rk_set_plan_offer(text, bigint, boolean) TO rekebo_app")

    op.execute(sa.text("INSERT INTO billing_settings (id) VALUES (:id)").bindparams(id=uuid7()))
    _seed_plus()


def _seed_plus() -> None:
    """The paid plan ships switched off with no price: a person must decide it (ADR-0032)."""
    plan_id = uuid7()
    op.execute(
        sa.text(
            "INSERT INTO plans (id, code, price, currency, interval, is_active) "
            "VALUES (:id, 'plus', 0, 'RWF', 'month', false)"
        ).bindparams(id=plan_id)
    )
    caps = sa.table(
        "plan_capabilities",
        sa.column("id", sa.UUID()),
        sa.column("plan_id", sa.UUID()),
        sa.column("capability", sa.String()),
        sa.column("value", postgresql.JSONB()),
    )
    values = {
        "staff.members_max": 10,
        "shop.photos_max": 10,
        "shop.categories_max": 10,
        "catalog.items_max": 200,
        "quotes.monthly_limit": 200,
        "search.priority_boost": False,
        "shop.subdomain": True,
    }
    op.bulk_insert(
        caps,
        [
            {"id": uuid7(), "plan_id": plan_id, "capability": k, "value": v}
            for k, v in values.items()
        ],
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION rk_set_plan_offer(text, bigint, boolean)")
    for table in (
        "ledger_entries",
        "ledger_accounts",
        "proof_windows",
        "invoices",
        "subscriptions",
        "billing_accounts",
        "billing_settings",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION rk_ledger_balanced()")
    op.execute("DROP FUNCTION rk_ledger_append_only()")
    # Shops on the paid plan go back to the pilot plan before it is removed.
    op.execute("ALTER TABLE businesses NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "UPDATE businesses SET plan_id = (SELECT id FROM plans WHERE code = 'pilot') "
        "WHERE plan_id = (SELECT id FROM plans WHERE code = 'plus')"
    )
    op.execute("ALTER TABLE businesses FORCE ROW LEVEL SECURITY")
    op.execute("DELETE FROM plans WHERE code = 'plus'")
