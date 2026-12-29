"""sprint 21: Fleet - organisations, their devices and group quotes (expand only)

Revision ID: 0023
Revises: 0022
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = (
    "organizations",
    "organization_members",
    "organization_invitations",
    "organization_departments",
    "fleet_devices",
    "fleet_requests",
    "fleet_request_lines",
    "fleet_quotes",
    "fleet_quote_lines",
)


def _ts(name: str, *, now: bool = False, null: bool = True) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=null,
        server_default=sa.text("now()") if now else None,
    )


def _stamps() -> tuple[sa.Column, sa.Column]:  # type: ignore[type-arg]
    return _ts("created_at", now=True, null=False), _ts("updated_at", now=True, null=False)


def _ref(column: str, target: str, *, null: bool = False, ondelete: str = "CASCADE") -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        column, sa.UUID(), sa.ForeignKey(f"{target}.id", ondelete=ondelete), nullable=null
    )


def _id() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column("id", sa.UUID(), primary_key=True)


def _check(table: str, name: str, sql: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(sql, name=op.f(f"ck_{table}_{name}"))


def _slug_check(extra_excluded: frozenset[str] = frozenset()) -> None:
    """`/fleet` is now a web route, so no shop may take it as its address."""
    from app.modules.businesses.reserved_slugs import HARD_RESERVED, RESERVED_PREFIXES

    reserved = ", ".join(f"'{w}'" for w in sorted(HARD_RESERVED - extra_excluded))
    prefixes = " AND ".join(f"slug NOT LIKE '{p}%'" for p in RESERVED_PREFIXES)
    op.execute("ALTER TABLE businesses DROP CONSTRAINT ck_businesses_slug_reserved")
    # NOT VALID: a shop that claimed the word earlier keeps its printed address.
    op.execute(
        "ALTER TABLE businesses ADD CONSTRAINT ck_businesses_slug_reserved "
        f"CHECK (slug <> ALL (ARRAY[{reserved}]) AND {prefixes}) NOT VALID"
    )


def upgrade() -> None:
    _slug_check()
    op.create_table(
        "organizations",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("country_code", sa.String(2), nullable=False, server_default="RW"),
        _ref("district_id", "admin_areas", ondelete="RESTRICT"),
        sa.Column("contact_phone", sa.String(16), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="active"),
        sa.Column("device_limit", sa.Integer(), nullable=False),
        _ts("verified_at"),
        _ref("verified_by_user_id", "users", null=True, ondelete="SET NULL"),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        *_stamps(),
        _check("organizations", "kind", "kind IN ('school','clinic','ngo','office')"),
        _check("organizations", "status", "status IN ('active','closed')"),
        _check("organizations", "device_limit", "device_limit BETWEEN 1 AND 5000"),
    )
    op.create_table(
        "organization_members",
        _id(),
        _ref("organization_id", "organizations"),
        _ref("user_id", "users"),
        sa.Column("role", sa.String(10), nullable=False),
        *_stamps(),
        _check("organization_members", "role", "role IN ('admin','manager','viewer')"),
        sa.UniqueConstraint("organization_id", "user_id", name="uq_organization_members_person"),
    )
    op.create_index("ix_organization_members_user", "organization_members", ["user_id"])
    op.create_table(
        "organization_invitations",
        _id(),
        _ref("organization_id", "organizations"),
        sa.Column("phone_e164", sa.String(16), nullable=False),
        sa.Column("role", sa.String(10), nullable=False),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        _ref("invited_by_user_id", "users", null=True, ondelete="SET NULL"),
        _ts("expires_at", null=False),
        _ts("resolved_at"),
        *_stamps(),
        _check("organization_invitations", "role", "role IN ('admin','manager','viewer')"),
        _check(
            "organization_invitations",
            "status",
            "status IN ('pending','accepted','declined','revoked')",
        ),
    )
    op.create_index(
        "uq_organization_invitations_pending",
        "organization_invitations",
        ["organization_id", "phone_e164"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index("ix_organization_invitations_phone", "organization_invitations", ["phone_e164"])
    op.create_table(
        "organization_departments",
        _id(),
        _ref("organization_id", "organizations"),
        sa.Column("name", sa.String(60), nullable=False),
        *_stamps(),
    )
    op.create_index(
        "uq_organization_departments_name",
        "organization_departments",
        ["organization_id", sa.text("lower(name)")],
        unique=True,
    )
    op.create_table(
        "fleet_devices",
        _id(),
        _ref("organization_id", "organizations"),
        _ref("device_id", "devices"),
        _ref("department_id", "organization_departments", null=True, ondelete="SET NULL"),
        sa.Column("asset_tag", sa.String(40)),
        sa.Column("custodian", sa.String(60)),
        *_stamps(),
        sa.UniqueConstraint("organization_id", "device_id", name="uq_fleet_devices_device"),
    )
    op.create_index(
        "uq_fleet_devices_tag",
        "fleet_devices",
        ["organization_id", sa.text("lower(asset_tag)")],
        unique=True,
        postgresql_where=sa.text("asset_tag IS NOT NULL"),
    )
    op.create_table(
        "fleet_requests",
        _id(),
        _ref("organization_id", "organizations"),
        _ref("district_id", "admin_areas", ondelete="RESTRICT"),
        sa.Column("title", sa.String(80), nullable=False),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("accepted_quote_id", sa.UUID()),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        _ts("expires_at", null=False),
        _ts("awarded_at"),
        _ts("closed_at"),
        *_stamps(),
        _check(
            "fleet_requests",
            "status",
            "status IN ('open','awarded','completed','cancelled','expired')",
        ),
    )
    op.create_index("ix_fleet_requests_org", "fleet_requests", ["organization_id", "id"])
    op.create_index("ix_fleet_requests_board", "fleet_requests", ["status", "district_id", "id"])
    op.create_table(
        "fleet_request_lines",
        _id(),
        _ref("request_id", "fleet_requests"),
        _ref("device_id", "devices"),
        _ref("department_id", "organization_departments", null=True, ondelete="SET NULL"),
        _ref("category_id", "categories", ondelete="RESTRICT"),
        sa.Column("problem", sa.String(300), nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("shop_note", sa.String(300), nullable=False, server_default=""),
        _ts("done_at"),
        _ts("confirmed_at"),
        sa.Column("confirmed_by_org", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_stamps(),
        _check(
            "fleet_request_lines",
            "status",
            "status IN ('pending','done','unrepairable','confirmed','cancelled')",
        ),
        sa.UniqueConstraint("request_id", "device_id", name="uq_fleet_request_lines_device"),
    )
    op.create_index("ix_fleet_request_lines_device", "fleet_request_lines", ["device_id", "status"])
    op.create_table(
        "fleet_quotes",
        _id(),
        _ref("business_id", "businesses", ondelete="RESTRICT"),
        _ref("request_id", "fleet_requests"),
        sa.Column("total", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RWF"),
        sa.Column("note", sa.String(500), nullable=False, server_default=""),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.Column("warranty_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="offered"),
        _ref("created_by_user_id", "users", null=True, ondelete="SET NULL"),
        *_stamps(),
        _check("fleet_quotes", "status", "status IN ('offered','accepted','declined','withdrawn')"),
        _check("fleet_quotes", "total", "total > 0"),
        _check("fleet_quotes", "days", "days BETWEEN 1 AND 90"),
        _check("fleet_quotes", "warranty_days", "warranty_days BETWEEN 0 AND 730"),
        sa.UniqueConstraint("request_id", "business_id", name="uq_fleet_quotes_shop"),
    )
    op.create_index("ix_fleet_quotes_business", "fleet_quotes", ["business_id", "id"])
    op.create_table(
        "fleet_quote_lines",
        _id(),
        _ref("quote_id", "fleet_quotes"),
        _ref("line_id", "fleet_request_lines"),
        sa.Column("amount", sa.BigInteger()),
        _ts("created_at", now=True, null=False),
        _check("fleet_quote_lines", "amount", "amount IS NULL OR amount > 0"),
        sa.UniqueConstraint("quote_id", "line_id", name="uq_fleet_quote_lines_line"),
    )

    # Only trusted server code reads or writes these: membership is checked in the service.
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
    mine = "business_id = app_business_id()"
    op.execute(f"CREATE POLICY fleet_quotes_tenant_read ON fleet_quotes FOR SELECT USING ({mine})")
    op.execute(
        "CREATE POLICY fleet_quotes_tenant_no_write ON fleet_quotes FOR UPDATE "
        f"USING ({mine}) WITH CHECK ({SYSTEM})"
    )


def downgrade() -> None:
    _slug_check(frozenset({"fleet"}))
    for table in reversed(TABLES):
        op.drop_table(table)
