"""sprint 20: Second-Life II - trade-ins, shop offers, value in share links (expand only)

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"


def _ts(name: str, *, now: bool = False, null: bool = True) -> sa.Column:  # type: ignore[type-arg]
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


def _scopes(values: str) -> None:
    op.execute("ALTER TABLE share_grants DROP CONSTRAINT ck_share_grants_scope")
    op.execute(
        "ALTER TABLE share_grants ADD CONSTRAINT ck_share_grants_scope "
        f"CHECK (scope <@ ARRAY[{values}]::varchar[] AND cardinality(scope) >= 1)"
    )


def upgrade() -> None:
    op.create_table(
        "trade_ins",
        sa.Column("id", sa.UUID(), primary_key=True),
        sa.Column("owner_ref", sa.String(80), nullable=False),
        _ref("user_id", "users", null=True, ondelete="SET NULL"),
        _ref("device_id", "devices", null=True, ondelete="SET NULL"),
        _ref("category_id", "categories"),
        _ref("device_model_id", "device_models", null=True),
        _ref("district_id", "admin_areas"),
        sa.Column("checks", postgresql.JSONB(), nullable=False),
        sa.Column("grade", sa.String(1), nullable=False),
        sa.Column("note", sa.String(300), nullable=False, server_default=""),
        _ref("target_listing_id", "device_listings", null=True, ondelete="SET NULL"),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("accepted_offer_id", sa.UUID()),
        _ref("transfer_id", "device_transfers", null=True, ondelete="SET NULL"),
        _ts("expires_at", null=False),
        _ts("completed_at"),
        _ts("created_at", now=True, null=False),
        _ts("updated_at", now=True, null=False),
        sa.CheckConstraint(
            "status IN ('open','accepted','completed','cancelled','expired')",
            name=op.f("ck_trade_ins_status"),
        ),
        sa.CheckConstraint("grade IN ('a','b','c','d')", name=op.f("ck_trade_ins_grade")),
    )
    op.create_index("ix_trade_ins_owner", "trade_ins", ["owner_ref", "id"])
    op.create_index("ix_trade_ins_board", "trade_ins", ["status", "district_id", "id"])
    op.create_index("ix_trade_ins_model", "trade_ins", ["device_model_id", "completed_at"])
    op.create_index(
        "uq_trade_ins_device_live",
        "trade_ins",
        ["device_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('open','accepted') AND device_id IS NOT NULL"),
    )
    op.create_table(
        "trade_in_offers",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("trade_in_id", "trade_ins", ondelete="CASCADE"),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RWF"),
        sa.Column("note", sa.String(300), nullable=False, server_default=""),
        sa.Column("status", sa.String(10), nullable=False, server_default="offered"),
        sa.Column("revised_amount", sa.BigInteger()),
        sa.Column("revision_note", sa.String(300), nullable=False, server_default=""),
        _ts("created_at", now=True, null=False),
        _ts("updated_at", now=True, null=False),
        sa.CheckConstraint(
            "status IN ('offered','accepted','declined','withdrawn')",
            name=op.f("ck_trade_in_offers_status"),
        ),
        sa.CheckConstraint("amount > 0", name=op.f("ck_trade_in_offers_amount")),
        sa.CheckConstraint(
            "revised_amount IS NULL OR revised_amount > 0",
            name=op.f("ck_trade_in_offers_revised_amount"),
        ),
    )
    op.create_index("ix_trade_in_offers_shop", "trade_in_offers", ["business_id", "trade_in_id"])
    op.create_index(
        "uq_trade_in_offers_live",
        "trade_in_offers",
        ["trade_in_id", "business_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('offered','accepted')"),
    )
    # trade_ins belong to a person: only trusted server code reads or writes them.
    for table in ("trade_ins", "trade_in_offers"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
    mine = "business_id = app_business_id()"
    op.execute(
        f"CREATE POLICY trade_in_offers_tenant_read ON trade_in_offers FOR SELECT USING ({mine})"
    )
    op.execute(
        "CREATE POLICY trade_in_offers_tenant_no_write ON trade_in_offers FOR UPDATE "
        f"USING ({mine}) WITH CHECK ({SYSTEM})"
    )
    _scopes("'identity','health','history','value'")


def downgrade() -> None:
    # Forced row security would hide every row from the migrator and the cleanup would do nothing.
    op.execute("ALTER TABLE share_grants NO FORCE ROW LEVEL SECURITY")
    op.execute("DELETE FROM share_grants WHERE scope <@ ARRAY['value']::varchar[]")
    op.execute("UPDATE share_grants SET scope = array_remove(scope, 'value')")
    _scopes("'identity','health','history'")
    op.execute("ALTER TABLE share_grants FORCE ROW LEVEL SECURITY")
    op.drop_table("trade_in_offers")
    op.drop_table("trade_ins")
