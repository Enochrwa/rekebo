"""sprint 14: Parts Radar I — suppliers, parts, compatibility, reports, demand (expand only)

Revision ID: 0016
Revises: 0015
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from app.db.uuid7 import uuid7

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = (
    "supplier_profiles",
    "supplier_parts",
    "supplier_part_models",
    "part_reports",
    "part_searches",
    "part_search_usage",
)
GRADES = "'genuine','oem','aftermarket_a','aftermarket_b','refurbished','used'"
NEW_CATEGORIES = (
    ("charging-ports", {"en": "Charging ports", "fr": "Ports de charge"}),
    ("cameras", {"en": "Cameras & lenses", "fr": "Caméras et objectifs"}),
    ("speakers-mics", {"en": "Speakers & microphones", "fr": "Haut-parleurs et micros"}),
)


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
        "supplier_profiles",
        _id(),
        _ref("business_id", "businesses"),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("about", sa.String(300), nullable=False, server_default=""),
        sa.Column("delivers", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("delivery_note", sa.String(160), nullable=False, server_default=""),
        _ts("applied_at"),
        _ts("decided_at", null=True),
        _ref("decided_by", "users", null=True, ondelete="SET NULL"),
        sa.Column("reason", sa.String(20)),
        *_stamps(),
        sa.UniqueConstraint("business_id", name="uq_supplier_profiles_business"),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','suspended')",
            name=op.f("ck_supplier_profiles_status"),
        ),
    )
    op.create_table(
        "supplier_parts",
        _id(),
        _ref("business_id", "businesses"),
        _ref("category_id", "categories"),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("brand", sa.String(60)),
        sa.Column("sku", sa.String(40)),
        sa.Column("part_grade", sa.String(16), nullable=False),
        sa.Column("price", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RWF"),
        sa.Column("stock_qty", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("warranty_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="active"),
        _ts("last_confirmed_at"),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        *_stamps(),
        sa.CheckConstraint(f"part_grade IN ({GRADES})", name=op.f("ck_supplier_parts_part_grade")),
        sa.CheckConstraint(
            "status IN ('active','archived')", name=op.f("ck_supplier_parts_status")
        ),
        sa.CheckConstraint("price > 0", name=op.f("ck_supplier_parts_price")),
        sa.CheckConstraint("stock_qty >= 0", name=op.f("ck_supplier_parts_stock_qty")),
        sa.CheckConstraint(
            "warranty_days BETWEEN 0 AND 730", name=op.f("ck_supplier_parts_warranty_days")
        ),
    )
    op.create_index(
        "ix_supplier_parts_business",
        "supplier_parts",
        ["business_id", "status", "last_confirmed_at"],
    )
    op.create_index("ix_supplier_parts_fresh", "supplier_parts", ["status", "last_confirmed_at"])
    op.execute(
        "CREATE UNIQUE INDEX uq_supplier_parts_sku ON supplier_parts (business_id, lower(sku)) "
        "WHERE status = 'active' AND sku IS NOT NULL"
    )
    op.create_table(
        "supplier_part_models",
        _id(),
        _ref("business_id", "businesses"),
        _ref("part_id", "supplier_parts", ondelete="CASCADE"),
        _ref("device_model_id", "device_models"),
        *_stamps(),
        sa.UniqueConstraint("part_id", "device_model_id", name="uq_supplier_part_models_part"),
    )
    op.create_index("ix_supplier_part_models_model", "supplier_part_models", ["device_model_id"])
    op.create_table(
        "part_reports",
        _id(),
        _ref("business_id", "businesses"),
        _ref("part_id", "supplier_parts", ondelete="CASCADE"),
        _ref("reporter_business_id", "businesses"),
        sa.Column("reason", sa.String(16), nullable=False),
        _ts("resolved_at", null=True),
        *_stamps(),
        sa.CheckConstraint(
            "reason IN ('out_of_stock','wrong_price','wrong_model','no_answer')",
            name=op.f("ck_part_reports_reason"),
        ),
    )
    op.create_index(
        "uq_part_reports_open",
        "part_reports",
        ["part_id", "reporter_business_id"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    op.create_table(
        "part_searches",
        _id(),
        _ref("business_id", "businesses"),
        _ref("device_model_id", "device_models"),
        _ref("category_id", "categories", null=True),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("unmet", sa.Boolean(), nullable=False),
        *_stamps(),
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_part_searches_day ON part_searches (business_id, device_model_id, "
        "coalesce(category_id, '00000000-0000-0000-0000-000000000000'::uuid), day)"
    )
    op.create_index("ix_part_searches_day", "part_searches", ["day"])
    op.create_table(
        "part_search_usage",
        _id(),
        _ref("business_id", "businesses"),
        _ts("window_start"),
        sa.Column("searches", sa.Integer(), nullable=False),
        *_stamps(),
        sa.UniqueConstraint("business_id", "window_start", name="uq_part_search_usage_business"),
    )

    # A shop reads its own rows; only trusted server code (the system context) writes them.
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
    _seed_categories()


def _seed_categories() -> None:
    parent = (
        op.get_bind().execute(sa.text("SELECT id FROM categories WHERE slug = 'parts'")).scalar()
    )
    # Idempotent: a downgrade keeps these rows, so upgrading again must not collide.
    insert = sa.text(
        "INSERT INTO categories (id, parent_id, kind, slug, names, sort_order) "
        "VALUES (:id, :parent, 'part', :slug, CAST(:names AS jsonb), :sort) "
        "ON CONFLICT (slug) DO NOTHING"
    )
    for i, (slug, names) in enumerate(NEW_CATEGORIES):
        op.execute(
            insert.bindparams(
                id=uuid7(), parent=parent, slug=slug, names=json.dumps(names), sort=100 + i
            )
        )


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    # The new categories stay: shops may already use them.
