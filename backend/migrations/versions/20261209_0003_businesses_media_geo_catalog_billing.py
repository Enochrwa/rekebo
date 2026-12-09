"""Sprint 2: admin areas, categories, plans/capabilities, businesses (+RLS), media assets.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from app.db.uuid7 import uuid7
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "admin_areas",
        sa.Column("country_code", sa.String(length=2), server_default="RW", nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name_rw", sa.String(length=120), nullable=False),
        sa.Column("name_en", sa.String(length=120), nullable=False),
        sa.Column("name_fr", sa.String(length=120), nullable=False),
        sa.Column(
            "centroid",
            geoalchemy2.types.Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
            ),
            nullable=True,
        ),
        sa.Column(
            "geom",
            geoalchemy2.types.Geometry(
                geometry_type="MULTIPOLYGON",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeomFromEWKT",
                name="geometry",
            ),
            nullable=True,
        ),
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
        sa.CheckConstraint("country_code ~ '^[A-Z]{2}$'", name=op.f("ck_admin_areas_country_code")),
        sa.CheckConstraint(
            "level IN ('province','district','sector','cell','village')",
            name=op.f("ck_admin_areas_level"),
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["admin_areas.id"],
            name=op.f("fk_admin_areas_parent_id_admin_areas"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_areas")),
    )
    op.create_index(
        "ix_admin_areas_country_level", "admin_areas", ["country_code", "level"], unique=False
    )
    op.create_index("ix_admin_areas_parent", "admin_areas", ["parent_id"], unique=False)
    op.create_index("uq_admin_areas_code", "admin_areas", ["code"], unique=True)
    op.create_table(
        "categories",
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("slug", sa.String(length=60), nullable=False),
        sa.Column(
            "names",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.CheckConstraint(
            "kind IN ('service','product','part','device')", name=op.f("ck_categories_kind")
        ),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_categories_slug")),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["categories.id"],
            name=op.f("fk_categories_parent_id_categories"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
    )
    op.create_index("ix_categories_parent", "categories", ["parent_id"], unique=False)
    op.create_index("uq_categories_slug", "categories", ["slug"], unique=True)
    op.create_table(
        "plans",
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("price", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="RWF", nullable=False),
        sa.Column("interval", sa.String(length=8), server_default="month", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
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
        sa.CheckConstraint("interval IN ('month','year')", name=op.f("ck_plans_interval")),
        sa.CheckConstraint("price >= 0", name=op.f("ck_plans_price")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plans")),
    )
    op.create_index("uq_plans_code", "plans", ["code"], unique=True)
    op.create_table(
        "media_assets",
        sa.Column("owner_user_id", sa.UUID(), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("classification", sa.String(length=2), nullable=False),
        sa.Column("bucket", sa.String(length=10), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("declared_content_type", sa.String(length=40), nullable=False),
        sa.Column("declared_size_bytes", sa.Integer(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.LargeBinary(length=32), nullable=True),
        sa.Column(
            "variants",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.CheckConstraint(
            "classification IN ('C0','C2')", name=op.f("ck_media_assets_classification")
        ),
        sa.CheckConstraint(
            "purpose IN ('shop_logo','shop_cover','shop_photo','request_photo','evidence')",
            name=op.f("ck_media_assets_purpose"),
        ),
        sa.CheckConstraint(
            "status IN ('pending','ready','rejected')", name=op.f("ck_media_assets_status")
        ),
        sa.ForeignKeyConstraint(
            ["owner_user_id"],
            ["users.id"],
            name=op.f("fk_media_assets_owner_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_assets")),
    )
    op.create_index("ix_media_assets_expires", "media_assets", ["expires_at"], unique=False)
    op.create_index(
        "ix_media_assets_owner_status", "media_assets", ["owner_user_id", "status"], unique=False
    )
    op.create_table(
        "plan_capabilities",
        sa.Column("plan_id", sa.UUID(), nullable=False),
        sa.Column("capability", sa.String(length=80), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["plans.id"],
            name=op.f("fk_plan_capabilities_plan_id_plans"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan_capabilities")),
    )
    op.create_index(
        "uq_plan_capabilities_plan_cap", "plan_capabilities", ["plan_id", "capability"], unique=True
    )
    op.create_table(
        "businesses",
        sa.Column("slug", sa.String(length=32), nullable=False),
        sa.Column("public_code", sa.String(length=12), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("lang", sa.String(length=2), server_default="rw", nullable=False),
        sa.Column("country_code", sa.String(length=2), server_default="RW", nullable=False),
        sa.Column("admin_area_id", sa.UUID(), nullable=False),
        sa.Column("address_hint", sa.String(length=160), nullable=True),
        sa.Column("lat", sa.Float(precision=53), nullable=True),
        sa.Column("lng", sa.Float(precision=53), nullable=True),
        sa.Column(
            "location",
            geoalchemy2.types.Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
            ),
            sa.Computed(
                "CASE WHEN lat IS NULL THEN NULL ELSE ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography END",
                persisted=True,
            ),
            nullable=True,
        ),
        sa.Column("timezone", sa.String(length=40), server_default="Africa/Kigali", nullable=False),
        sa.Column("contact_phone", sa.String(length=16), nullable=True),
        sa.Column("whatsapp_phone", sa.String(length=16), nullable=True),
        sa.Column("verification_tier", sa.String(length=10), server_default="none", nullable=False),
        sa.Column("status", sa.String(length=10), server_default="active", nullable=False),
        sa.Column("plan_id", sa.UUID(), nullable=False),
        sa.Column("logo_media_id", sa.UUID(), nullable=True),
        sa.Column("cover_media_id", sa.UUID(), nullable=True),
        sa.Column("created_by_user_id", sa.UUID(), nullable=False),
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
        sa.CheckConstraint(
            "contact_phone IS NULL OR contact_phone ~ '^\\+[1-9][0-9]{7,14}$'",
            name=op.f("ck_businesses_contact_phone"),
        ),
        sa.CheckConstraint("country_code ~ '^[A-Z]{2}$'", name=op.f("ck_businesses_country_code")),
        sa.CheckConstraint("lang IN ('rw', 'en', 'fr', 'sw')", name=op.f("ck_businesses_lang")),
        sa.CheckConstraint(
            "slug <> ALL (ARRAY['about', 'account', 'admin', 'admin-official', 'agent', 'airtel', 'api', 'app', 'apple', 'assets', 'auth', 'bdi', 'bi', 'billing', 'bk', 'blog', 'bnr', 'burundi', 'careers', 'cart', 'cdn', 'checkout', 'congo', 'contact', 'dashboard', 'dev', 'developers', 'device', 'devices', 'docs', 'download', 'downloads', 'drc', 'email', 'en', 'eng', 'english', 'equity', 'facebook', 'fake', 'faq', 'favicon', 'feed', 'files', 'find', 'fleet', 'fr', 'fra', 'fraud', 'french', 'ftp', 'google', 'health', 'help', 'home', 'huawei', 'images', 'img', 'impact', 'index', 'infinix', 'inspect', 'inspections', 'isis', 'itel', 'jobs', 'ke', 'ken', 'kenya', 'kigali', 'kin', 'kinyarwanda', 'legal', 'login', 'logout', 'manifest', 'marketplace', 'media', 'metrics', 'mobicash', 'momo', 'mtn', 'nazi', 'news', 'nokia', 'official', 'offline', 'oppo', 'parts', 'passport', 'pay', 'payments', 'plans', 'porn', 'press', 'pricing', 'privacy', 'public', 'qr', 'quote', 'quotes', 'rdb', 'ready', 'register', 'rekebo', 'request', 'requests', 'review', 'reviews', 'robots', 'rura', 'rw', 'rwa', 'rwanda', 'samsung', 'scam', 'search', 'settings', 'sex', 'shop', 'shops', 'signin', 'signup', 'sitemap', 'staging', 'static', 'status', 'store', 'support', 'sw', 'swa', 'swahili', 'tanzania', 'team', 'tecno', 'terms', 'test', 'ticket', 'tickets', 'tigo', 'tz', 'tza', 'ug', 'uga', 'uganda', 'uploads', 'verify', 'vivo', 'well-known', 'whatsapp', 'www', 'xiaomi', 'xxx']) AND slug NOT LIKE 'rekebo%'",
            name=op.f("ck_businesses_slug_reserved"),
        ),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(slug) BETWEEN 3 AND 32 AND slug !~ '^[0-9]+$'",
            name=op.f("ck_businesses_slug_format"),
        ),
        sa.CheckConstraint(
            "status IN ('active', 'suspended', 'closed')", name=op.f("ck_businesses_status")
        ),
        sa.CheckConstraint(
            "verification_tier IN ('none', 'basic', 'verified', 'trusted')",
            name=op.f("ck_businesses_verification_tier"),
        ),
        sa.CheckConstraint(
            "whatsapp_phone IS NULL OR whatsapp_phone ~ '^\\+[1-9][0-9]{7,14}$'",
            name=op.f("ck_businesses_whatsapp_phone"),
        ),
        sa.CheckConstraint(
            "(lat IS NULL) = (lng IS NULL)", name=op.f("ck_businesses_lat_lng_together")
        ),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 2 AND 80", name=op.f("ck_businesses_name_length")
        ),
        sa.CheckConstraint(
            "char_length(public_code) = 12", name=op.f("ck_businesses_public_code_length")
        ),
        sa.CheckConstraint("lat IS NULL OR lat BETWEEN -90 AND 90", name=op.f("ck_businesses_lat")),
        sa.CheckConstraint(
            "lng IS NULL OR lng BETWEEN -180 AND 180", name=op.f("ck_businesses_lng")
        ),
        sa.ForeignKeyConstraint(
            ["admin_area_id"],
            ["admin_areas.id"],
            name=op.f("fk_businesses_admin_area_id_admin_areas"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cover_media_id"],
            ["media_assets.id"],
            name=op.f("fk_businesses_cover_media_id_media_assets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_businesses_created_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["logo_media_id"],
            ["media_assets.id"],
            name=op.f("fk_businesses_logo_media_id_media_assets"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["plans.id"], name=op.f("fk_businesses_plan_id_plans"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_businesses")),
    )
    op.create_index("ix_businesses_admin_area", "businesses", ["admin_area_id"], unique=False)
    op.create_index("ix_businesses_created_by", "businesses", ["created_by_user_id"], unique=False)
    op.create_index(
        "ix_businesses_location", "businesses", ["location"], unique=False, postgresql_using="gist"
    )
    op.create_index("uq_businesses_public_code", "businesses", ["public_code"], unique=True)
    op.create_index("uq_businesses_slug", "businesses", ["slug"], unique=True)
    op.create_table(
        "business_categories",
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_business_categories_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.id"],
            name=op.f("fk_business_categories_category_id_categories"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_categories")),
    )
    op.create_index(
        "ix_business_categories_category", "business_categories", ["category_id"], unique=False
    )
    op.create_index(
        "uq_business_categories_pair",
        "business_categories",
        ["business_id", "category_id"],
        unique=True,
    )
    op.create_table(
        "business_hours",
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("opens", sa.Time(), nullable=False),
        sa.Column("closes", sa.Time(), nullable=False),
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
        sa.CheckConstraint("closes > opens", name=op.f("ck_business_hours_interval")),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name=op.f("ck_business_hours_weekday")),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_business_hours_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_hours")),
    )
    op.create_index(
        "ix_business_hours_business", "business_hours", ["business_id", "weekday"], unique=False
    )
    op.create_table(
        "business_photos",
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("media_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.SmallInteger(), server_default="0", nullable=False),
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
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_business_photos_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_assets.id"],
            name=op.f("fk_business_photos_media_id_media_assets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_photos")),
    )
    op.create_index(
        "ix_business_photos_business", "business_photos", ["business_id", "position"], unique=False
    )
    op.create_index(
        "uq_business_photos_pair", "business_photos", ["business_id", "media_id"], unique=True
    )
    op.create_table(
        "invitations",
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("phone_e164", sa.String(length=16), nullable=False),
        sa.Column("role", sa.String(length=12), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("invited_by_user_id", sa.UUID(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "role IN ('manager', 'technician', 'cashier')", name=op.f("ck_invitations_role")
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'declined', 'revoked')",
            name=op.f("ck_invitations_status"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_invitations_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"],
            ["users.id"],
            name=op.f("fk_invitations_invited_by_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invitations")),
    )
    op.create_index("ix_invitations_phone", "invitations", ["phone_e164"], unique=False)
    op.create_index(
        "uq_invitations_one_pending",
        "invitations",
        ["business_id", "phone_e164"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "memberships",
        sa.Column("business_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role", sa.String(length=12), nullable=False),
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
        sa.CheckConstraint(
            "role IN ('owner', 'manager', 'technician', 'cashier')",
            name=op.f("ck_memberships_role"),
        ),
        sa.ForeignKeyConstraint(
            ["business_id"],
            ["businesses.id"],
            name=op.f("fk_memberships_business_id_businesses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_memberships_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memberships")),
    )
    op.create_index("ix_memberships_user", "memberships", ["user_id"], unique=False)
    op.create_index(
        "uq_memberships_business_user", "memberships", ["business_id", "user_id"], unique=True
    )

    op.create_table(
        "business_slugs",
        sa.Column("slug", sa.String(length=32), nullable=False),
        sa.Column("holder_id", sa.UUID(), nullable=False),
        sa.Column(
            "claimed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["holder_id"],
            ["businesses.id"],
            name=op.f("fk_business_slugs_holder_id_businesses"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("slug", name=op.f("pk_business_slugs")),
    )
    _rls()
    _grants()
    _seed()


TENANT_TABLES = (
    "memberships",
    "invitations",
    "business_hours",
    "business_categories",
    "business_photos",
)
PUBLIC_READ_TABLES = ("business_hours", "business_categories", "business_photos")


def _rls() -> None:
    # Policies read the transaction-local context set by `set_rls_context` (ADR-0003).
    for fn, setting in (("app_user_id", "app.user_id"), ("app_business_id", "app.business_id")):
        op.execute(
            f"CREATE FUNCTION {fn}() RETURNS uuid LANGUAGE sql STABLE AS "
            f"$$ SELECT nullif(current_setting('{setting}', true), '')::uuid $$"
        )
    for table in ("businesses", *TENANT_TABLES):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")

    # businesses = tenant root: publicly readable while active; members always see their own.
    op.execute(
        "CREATE POLICY businesses_select ON businesses FOR SELECT USING ("
        "status = 'active' OR id = app_business_id() OR EXISTS ("
        "SELECT 1 FROM memberships m WHERE m.business_id = businesses.id "
        "AND m.user_id = app_user_id()))"
    )
    op.execute(
        "CREATE POLICY businesses_insert ON businesses FOR INSERT WITH CHECK ("
        "app_user_id() IS NOT NULL AND created_by_user_id = app_user_id())"
    )
    op.execute(
        "CREATE POLICY businesses_update ON businesses FOR UPDATE "
        "USING (id = app_business_id()) WITH CHECK (id = app_business_id())"
    )  # no DELETE policy: shops are closed (status), never deleted

    for table in TENANT_TABLES:
        op.execute(
            f"CREATE POLICY {table}_tenant ON {table} FOR ALL "
            "USING (business_id = app_business_id()) WITH CHECK (business_id = app_business_id())"
        )
    for table in PUBLIC_READ_TABLES:
        op.execute(
            f"CREATE POLICY {table}_public_read ON {table} FOR SELECT USING (EXISTS ("
            f"SELECT 1 FROM businesses b WHERE b.id = {table}.business_id AND b.status = 'active'))"
        )
    # A user can always list their own memberships (to find their shops before any shop context).
    op.execute(
        "CREATE POLICY memberships_self_read ON memberships FOR SELECT USING (user_id = app_user_id())"
    )
    # An invitee sees invitations addressed to a phone number they have verified.
    op.execute(
        "CREATE POLICY invitations_invitee_read ON invitations FOR SELECT USING (EXISTS ("
        "SELECT 1 FROM user_identifiers ui WHERE ui.user_id = app_user_id() AND ui.kind = 'phone' "
        "AND ui.verified_at IS NOT NULL AND ui.value_normalised = invitations.phone_e164))"
    )


def _grants() -> None:
    # Catalogues are edited by migrations / the admin role only.
    for table in ("admin_areas", "categories", "plans", "plan_capabilities"):
        op.execute(f"REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON {table} FROM rekebo_app")
    op.execute("REVOKE DELETE, TRUNCATE ON businesses FROM rekebo_app")
    # Slugs are claimed forever: append-only for the application role.
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON business_slugs FROM rekebo_app")


PROVINCES = [
    ("KGL", "Umujyi wa Kigali", "City of Kigali", "Ville de Kigali"),
    ("SOU", "Amajyepfo", "Southern Province", "Province du Sud"),
    ("WES", "Iburengerazuba", "Western Province", "Province de l'Ouest"),
    ("NOR", "Amajyaruguru", "Northern Province", "Province du Nord"),
    ("EST", "Iburasirazuba", "Eastern Province", "Province de l'Est"),
]
DISTRICTS = {
    "KGL": ["Gasabo", "Kicukiro", "Nyarugenge"],
    "SOU": [
        "Gisagara",
        "Huye",
        "Kamonyi",
        "Muhanga",
        "Nyamagabe",
        "Nyanza",
        "Nyaruguru",
        "Ruhango",
    ],
    "WES": ["Karongi", "Ngororero", "Nyabihu", "Nyamasheke", "Rubavu", "Rusizi", "Rutsiro"],
    "NOR": ["Burera", "Gakenke", "Gicumbi", "Musanze", "Rulindo"],
    "EST": ["Bugesera", "Gatsibo", "Kayonza", "Kirehe", "Ngoma", "Nyagatare", "Rwamagana"],
}
# slug, kind, {lang: name}, children[(slug, {lang: name})]
CATEGORIES = [
    (
        "phones",
        "device",
        {"en": "Phones & tablets", "fr": "Téléphones et tablettes", "rw": "Telefoni"},
        [
            ("smartphones", {"en": "Smartphones", "fr": "Smartphones"}),
            ("feature-phones", {"en": "Feature phones", "fr": "Téléphones basiques"}),
            ("tablets", {"en": "Tablets", "fr": "Tablettes"}),
        ],
    ),
    (
        "computers",
        "device",
        {"en": "Computers", "fr": "Ordinateurs", "rw": "Mudasobwa"},
        [
            ("laptops", {"en": "Laptops", "fr": "Ordinateurs portables"}),
            ("desktops", {"en": "Desktops", "fr": "Ordinateurs de bureau"}),
            ("printers", {"en": "Printers", "fr": "Imprimantes"}),
        ],
    ),
    (
        "tv-audio",
        "device",
        {"en": "TV & audio", "fr": "TV et audio", "rw": "Televiziyo"},
        [
            ("televisions", {"en": "Televisions", "fr": "Téléviseurs"}),
            ("decoders", {"en": "Decoders & dishes", "fr": "Décodeurs et antennes"}),
            ("speakers", {"en": "Speakers & audio", "fr": "Haut-parleurs et audio"}),
        ],
    ),
    (
        "appliances",
        "device",
        {"en": "Home appliances", "fr": "Électroménager"},
        [
            ("fridges", {"en": "Fridges & freezers", "fr": "Réfrigérateurs et congélateurs"}),
            ("washing-machines", {"en": "Washing machines", "fr": "Machines à laver"}),
            ("cookers", {"en": "Cookers & microwaves", "fr": "Cuisinières et micro-ondes"}),
            (
                "water-heaters",
                {"en": "Water heaters & kettles", "fr": "Chauffe-eau et bouilloires"},
            ),
        ],
    ),
    (
        "solar",
        "device",
        {"en": "Solar & power", "fr": "Solaire et énergie"},
        [
            ("solar-panels", {"en": "Solar panels", "fr": "Panneaux solaires"}),
            ("inverters", {"en": "Inverters & batteries", "fr": "Onduleurs et batteries"}),
            ("solar-lights", {"en": "Solar lights & kits", "fr": "Lampes et kits solaires"}),
        ],
    ),
    (
        "parts",
        "part",
        {"en": "Spare parts & accessories", "fr": "Pièces détachées et accessoires"},
        [
            ("screens", {"en": "Screens & displays", "fr": "Écrans"}),
            ("batteries", {"en": "Batteries", "fr": "Batteries"}),
            ("chargers", {"en": "Chargers & cables", "fr": "Chargeurs et câbles"}),
            ("cases", {"en": "Cases & protectors", "fr": "Coques et protections"}),
        ],
    ),
]
FREE_CAPABILITIES = {  # pilot defaults — plans are data, edit rows not code (ADR-0013)
    "staff.members_max": 3,
    "shop.photos_max": 6,
    "shop.categories_max": 8,
    "catalog.items_max": 25,
    "quotes.monthly_limit": 10,
    "search.priority_boost": False,
}


def _seed() -> None:
    areas = sa.table(
        "admin_areas",
        sa.column("id", sa.UUID()),
        sa.column("country_code", sa.String()),
        sa.column("level", sa.String()),
        sa.column("parent_id", sa.UUID()),
        sa.column("code", sa.String()),
        sa.column("name_rw", sa.String()),
        sa.column("name_en", sa.String()),
        sa.column("name_fr", sa.String()),
    )
    rows = []
    for code, rw, en, fr in PROVINCES:
        pid = uuid7()
        rows.append(
            {
                "id": pid,
                "country_code": "RW",
                "level": "province",
                "parent_id": None,
                "code": f"RW-{code}",
                "name_rw": rw,
                "name_en": en,
                "name_fr": fr,
            }
        )
        for d in DISTRICTS[code]:
            rows.append(
                {
                    "id": uuid7(),
                    "country_code": "RW",
                    "level": "district",
                    "parent_id": pid,
                    "code": f"RW-{code}-{d.upper()}",
                    "name_rw": d,
                    "name_en": d,
                    "name_fr": d,
                }
            )
    op.bulk_insert(areas, rows)

    cats = sa.table(
        "categories",
        sa.column("id", sa.UUID()),
        sa.column("parent_id", sa.UUID()),
        sa.column("kind", sa.String()),
        sa.column("slug", sa.String()),
        sa.column("names", postgresql.JSONB()),
        sa.column("sort_order", sa.Integer()),
    )
    crow = []
    for i, (slug, kind, names, children) in enumerate(CATEGORIES):
        pid = uuid7()
        crow.append(
            {
                "id": pid,
                "parent_id": None,
                "kind": kind,
                "slug": slug,
                "names": names,
                "sort_order": i,
            }
        )
        for j, (cslug, cnames) in enumerate(children):
            crow.append(
                {
                    "id": uuid7(),
                    "parent_id": pid,
                    "kind": kind,
                    "slug": cslug,
                    "names": cnames,
                    "sort_order": j,
                }
            )
    op.bulk_insert(cats, crow)

    plans = sa.table(
        "plans",
        sa.column("id", sa.UUID()),
        sa.column("code", sa.String()),
        sa.column("price", sa.BigInteger()),
        sa.column("currency", sa.String()),
        sa.column("interval", sa.String()),
    )
    free = uuid7()
    op.bulk_insert(
        plans, [{"id": free, "code": "free", "price": 0, "currency": "RWF", "interval": "month"}]
    )
    caps = sa.table(
        "plan_capabilities",
        sa.column("id", sa.UUID()),
        sa.column("plan_id", sa.UUID()),
        sa.column("capability", sa.String()),
        sa.column("value", postgresql.JSONB()),
    )
    op.bulk_insert(
        caps,
        [
            {"id": uuid7(), "plan_id": free, "capability": k, "value": v}
            for k, v in FREE_CAPABILITIES.items()
        ],
    )


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_business_id() CASCADE")
    op.execute("DROP FUNCTION IF EXISTS app_user_id() CASCADE")
    op.execute("DROP TABLE IF EXISTS business_slugs")
    op.drop_index("uq_memberships_business_user", table_name="memberships")
    op.drop_index("ix_memberships_user", table_name="memberships")
    op.drop_table("memberships")
    op.drop_index(
        "uq_invitations_one_pending",
        table_name="invitations",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index("ix_invitations_phone", table_name="invitations")
    op.drop_table("invitations")
    op.drop_index("uq_business_photos_pair", table_name="business_photos")
    op.drop_index("ix_business_photos_business", table_name="business_photos")
    op.drop_table("business_photos")
    op.drop_index("ix_business_hours_business", table_name="business_hours")
    op.drop_table("business_hours")
    op.drop_index("uq_business_categories_pair", table_name="business_categories")
    op.drop_index("ix_business_categories_category", table_name="business_categories")
    op.drop_table("business_categories")
    op.drop_index("uq_businesses_slug", table_name="businesses")
    op.drop_index("uq_businesses_public_code", table_name="businesses")
    op.drop_index("ix_businesses_location", table_name="businesses", postgresql_using="gist")
    op.drop_index("ix_businesses_created_by", table_name="businesses")
    op.drop_index("ix_businesses_admin_area", table_name="businesses")
    op.drop_table("businesses")
    op.drop_index("uq_plan_capabilities_plan_cap", table_name="plan_capabilities")
    op.drop_table("plan_capabilities")
    op.drop_index("ix_media_assets_owner_status", table_name="media_assets")
    op.drop_index("ix_media_assets_expires", table_name="media_assets")
    op.drop_table("media_assets")
    op.drop_index("uq_plans_code", table_name="plans")
    op.drop_table("plans")
    op.drop_index("uq_categories_slug", table_name="categories")
    op.drop_index("ix_categories_parent", table_name="categories")
    op.drop_table("categories")
    op.drop_index("uq_admin_areas_code", table_name="admin_areas")
    op.drop_index("ix_admin_areas_parent", table_name="admin_areas")
    op.drop_index("ix_admin_areas_country_level", table_name="admin_areas")
    op.drop_table("admin_areas")
