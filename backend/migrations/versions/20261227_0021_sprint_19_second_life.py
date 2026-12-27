"""sprint 19: Second-Life I - graded device listings and reports (expand only)

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = ("device_listings", "listing_reports")
PURPOSES = (
    "'shop_logo','shop_cover','shop_photo','request_photo','evidence','message_photo','receipt'"
)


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


def _purposes(values: str) -> None:
    op.execute("ALTER TABLE media_assets DROP CONSTRAINT ck_media_assets_purpose")
    op.execute(
        "ALTER TABLE media_assets ADD CONSTRAINT ck_media_assets_purpose "
        f"CHECK (purpose IN ({values}))"
    )


def upgrade() -> None:
    op.create_table(
        "device_listings",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        _ref("category_id", "categories"),
        _ref("device_model_id", "device_models", null=True),
        _ref("district_id", "admin_areas", null=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("description", sa.String(1000), nullable=False, server_default=""),
        sa.Column("price", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RWF"),
        sa.Column("warranty_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("declared_grade", sa.String(1), nullable=False),
        sa.Column("declared_checks", postgresql.JSONB(), nullable=False),
        sa.Column("defects", sa.String(300), nullable=False, server_default=""),
        sa.Column("parts_replaced", sa.String(300), nullable=False, server_default=""),
        sa.Column(
            "photo_ids",
            postgresql.ARRAY(sa.UUID()),
            nullable=False,
            server_default=sa.text("'{}'::uuid[]"),
        ),
        sa.Column("status", sa.String(10), nullable=False, server_default="draft"),
        _ts("hidden_at"),
        sa.Column("hidden_reason", sa.String(10)),
        _ref("device_id", "devices", null=True, ondelete="SET NULL"),
        sa.Column("device_owner_ref", sa.String(80)),
        sa.Column("inspection_checks", postgresql.JSONB()),
        sa.Column("inspected_grade", sa.String(1)),
        _ts("inspected_at"),
        _ref("inspected_by_user_id", "users", null=True, ondelete="SET NULL"),
        _ref("transfer_id", "device_transfers", null=True, ondelete="SET NULL"),
        _ts("published_at"),
        _ts("confirmed_at"),
        _ts("sold_at"),
        _ts("created_at", now=True, null=False),
        _ts("updated_at", now=True, null=False),
        sa.CheckConstraint(
            "status IN ('draft','published','sold','withdrawn')",
            name=op.f("ck_device_listings_status"),
        ),
        sa.CheckConstraint(
            "declared_grade IN ('a','b','c','d')", name=op.f("ck_device_listings_declared_grade")
        ),
        sa.CheckConstraint(
            "inspected_grade IS NULL OR inspected_grade IN ('a','b','c','d')",
            name=op.f("ck_device_listings_inspected_grade"),
        ),
        sa.CheckConstraint("price > 0", name=op.f("ck_device_listings_price")),
        sa.CheckConstraint(
            "warranty_days BETWEEN 0 AND 365", name=op.f("ck_device_listings_warranty_days")
        ),
        sa.CheckConstraint(
            "cardinality(photo_ids) <= 8", name=op.f("ck_device_listings_photo_ids")
        ),
        sa.CheckConstraint(
            "status <> 'published' OR confirmed_at IS NOT NULL",
            name=op.f("ck_device_listings_confirmed"),
        ),
    )
    op.create_index("ix_device_listings_business", "device_listings", ["business_id", "status"])
    op.create_index("ix_device_listings_browse", "device_listings", ["status", "category_id", "id"])
    op.create_index(
        "uq_device_listings_device_published",
        "device_listings",
        ["device_id"],
        unique=True,
        postgresql_where=sa.text("status = 'published' AND device_id IS NOT NULL"),
    )
    op.create_table(
        "listing_reports",
        sa.Column("id", sa.UUID(), primary_key=True),
        _ref("business_id", "businesses"),
        _ref("listing_id", "device_listings", ondelete="CASCADE"),
        _ref("reporter_user_id", "users", null=True, ondelete="SET NULL"),
        sa.Column("reason", sa.String(20), nullable=False),
        _ts("resolved_at"),
        _ts("created_at", now=True, null=False),
        _ts("updated_at", now=True, null=False),
        sa.CheckConstraint(
            "reason IN ('not_as_described','suspected_stolen','scam','already_sold','other')",
            name=op.f("ck_listing_reports_reason"),
        ),
    )
    op.create_index(
        "uq_listing_reports_open",
        "listing_reports",
        ["listing_id", "reporter_user_id"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )
    # A shop reads its own rows; only trusted server code writes. Buyers go through the service.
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
    _purposes(f"{PURPOSES},'listing_photo'")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.drop_table(table)
    # Photos already uploaded for listings would break the narrower check: keep it wide.
