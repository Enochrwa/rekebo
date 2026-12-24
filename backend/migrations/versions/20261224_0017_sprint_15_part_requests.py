"""sprint 15: Parts Radar II — requests to several suppliers and reservations (expand only)

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = ("part_requests", "part_request_lines")


def _id() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("id", sa.UUID(), primary_key=True)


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
        "part_requests",
        _id(),
        _ref("business_id", "businesses"),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        _ref("category_id", "categories"),
        _ref("device_model_id", "device_models", null=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("max_price", sa.BigInteger()),
        sa.Column("note", sa.String(200), nullable=False, server_default=""),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        _ts("expires_at"),
        _ts("closed_at", null=True),
        _ts("created_at", now=True),
        _ts("updated_at", now=True),
        sa.CheckConstraint(
            "status IN ('open','reserved','collected','cancelled','expired')",
            name=op.f("ck_part_requests_status"),
        ),
        sa.CheckConstraint("quantity BETWEEN 1 AND 20", name=op.f("ck_part_requests_quantity")),
        sa.CheckConstraint(
            "max_price IS NULL OR max_price > 0", name=op.f("ck_part_requests_max_price")
        ),
    )
    op.create_index(
        "ix_part_requests_business", "part_requests", ["business_id", "status", "created_at"]
    )
    op.create_index("ix_part_requests_open", "part_requests", ["status", "expires_at"])
    op.create_table(
        "part_request_lines",
        _id(),
        _ref("business_id", "businesses"),
        _ref("requester_business_id", "businesses"),
        _ref("request_id", "part_requests", ondelete="CASCADE"),
        _ref("part_id", "supplier_parts", null=True, ondelete="SET NULL"),
        sa.Column("status", sa.String(10), nullable=False, server_default="asked"),
        sa.Column("price", sa.BigInteger()),
        sa.Column("part_grade", sa.String(16)),
        sa.Column("warranty_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("held_qty", sa.Integer(), nullable=False, server_default="0"),
        _ts("hold_until", null=True),
        sa.Column("decline_reason", sa.String(16)),
        sa.Column("note", sa.String(160), nullable=False, server_default=""),
        _ts("answered_at", null=True),
        _ts("created_at", now=True),
        _ts("updated_at", now=True),
        sa.CheckConstraint(
            "status IN ('asked','held','chosen','collected','declined','released')",
            name=op.f("ck_part_request_lines_status"),
        ),
        sa.CheckConstraint("held_qty >= 0", name=op.f("ck_part_request_lines_held_qty")),
        sa.CheckConstraint("price IS NULL OR price > 0", name=op.f("ck_part_request_lines_price")),
        sa.UniqueConstraint("request_id", "business_id", name="uq_part_request_lines_request"),
    )
    op.create_index(
        "ix_part_request_lines_supplier",
        "part_request_lines",
        ["business_id", "status", "created_at"],
    )
    # As in 0016: a shop reads its own rows; only the system context writes. The other side of a
    # request is read in the service, after the membership check.
    mine = "business_id = app_business_id()"
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"CREATE POLICY {table}_tenant_read ON {table} FOR SELECT USING ({mine})")
        op.execute(
            f"CREATE POLICY {table}_tenant_no_write ON {table} FOR UPDATE "
            f"USING ({mine}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
