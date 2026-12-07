"""Sprint 2 follow-ups: pilot/free plans, admin-editable reserved terms, slug-change window,
NISR boundary columns.

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from app.db.uuid7 import uuid7
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Names that are fixed forever because they collide with web routes / locales / countries.
HARD_RESERVED = [
    "about",
    "account",
    "admin",
    "agent",
    "api",
    "app",
    "assets",
    "auth",
    "bdi",
    "bi",
    "billing",
    "blog",
    "burundi",
    "careers",
    "cart",
    "cdn",
    "checkout",
    "congo",
    "contact",
    "dashboard",
    "dev",
    "developers",
    "device",
    "devices",
    "docs",
    "download",
    "downloads",
    "drc",
    "email",
    "en",
    "eng",
    "english",
    "faq",
    "favicon",
    "feed",
    "files",
    "find",
    "fleet",
    "fr",
    "fra",
    "french",
    "ftp",
    "health",
    "help",
    "home",
    "images",
    "img",
    "impact",
    "index",
    "inspect",
    "inspections",
    "jobs",
    "ke",
    "ken",
    "kenya",
    "kigali",
    "kin",
    "kinyarwanda",
    "legal",
    "login",
    "logout",
    "manifest",
    "marketplace",
    "media",
    "metrics",
    "news",
    "offline",
    "parts",
    "passport",
    "pay",
    "payments",
    "plans",
    "press",
    "pricing",
    "privacy",
    "public",
    "qr",
    "quote",
    "quotes",
    "ready",
    "register",
    "request",
    "requests",
    "review",
    "reviews",
    "robots",
    "rw",
    "rwa",
    "rwanda",
    "search",
    "security",
    "settings",
    "shop",
    "shops",
    "signin",
    "signup",
    "sitemap",
    "staging",
    "static",
    "status",
    "store",
    "support",
    "sw",
    "swa",
    "swahili",
    "tanzania",
    "team",
    "terms",
    "test",
    "ticket",
    "tickets",
    "tiles",
    "tz",
    "tza",
    "ug",
    "uga",
    "uganda",
    "uploads",
    "verify",
    "well-known",
    "www",
]
# What the 0003 CHECK also contained (moved to the editable `reserved_slug_terms` table).
OLD_EXTRA = [
    "admin-official",
    "airtel",
    "apple",
    "bk",
    "bnr",
    "equity",
    "facebook",
    "fake",
    "fraud",
    "google",
    "huawei",
    "infinix",
    "isis",
    "itel",
    "mobicash",
    "momo",
    "mtn",
    "nazi",
    "nokia",
    "official",
    "oppo",
    "porn",
    "rdb",
    "rekebo",
    "rura",
    "samsung",
    "scam",
    "sex",
    "tecno",
    "tigo",
    "vivo",
    "whatsapp",
    "xiaomi",
    "xxx",
]
STARTER_TERMS = [
    ["verified", "contains", "trust_badge"],
    ["trusted", "contains", "trust_badge"],
    ["official", "contains", "trust_badge"],
    ["certified", "contains", "trust_badge"],
    ["rekebo", "contains", "trust_badge"],
    ["rura", "exact", "government"],
    ["rura", "prefix", "government"],
    ["rdb", "exact", "government"],
    ["rdb", "prefix", "government"],
    ["bnr", "exact", "government"],
    ["bnr", "prefix", "government"],
    ["rnp", "exact", "government"],
    ["rnp", "prefix", "government"],
    ["police", "exact", "government"],
    ["police", "prefix", "government"],
    ["minict", "exact", "government"],
    ["minict", "prefix", "government"],
    ["irembo", "exact", "government"],
    ["irembo", "prefix", "government"],
    ["gov", "exact", "government"],
    ["gov", "prefix", "government"],
    ["government", "exact", "government"],
    ["government", "prefix", "government"],
    ["ministry", "exact", "government"],
    ["ministry", "prefix", "government"],
    ["mtn", "exact", "brand"],
    ["airtel", "exact", "brand"],
    ["tigo", "exact", "brand"],
    ["bk", "exact", "brand"],
    ["equity", "exact", "brand"],
    ["momo", "exact", "brand"],
    ["mobicash", "exact", "brand"],
    ["whatsapp", "exact", "brand"],
    ["facebook", "exact", "brand"],
    ["google", "exact", "brand"],
    ["apple", "exact", "brand"],
    ["samsung", "exact", "brand"],
    ["tecno", "exact", "brand"],
    ["infinix", "exact", "brand"],
    ["itel", "exact", "brand"],
    ["huawei", "exact", "brand"],
    ["xiaomi", "exact", "brand"],
    ["oppo", "exact", "brand"],
    ["vivo", "exact", "brand"],
    ["nokia", "exact", "brand"],
    ["scam", "exact", "abusive"],
    ["fraud", "exact", "abusive"],
    ["fake", "exact", "abusive"],
    ["porn", "exact", "abusive"],
    ["sex", "exact", "abusive"],
    ["xxx", "exact", "abusive"],
    ["nazi", "exact", "abusive"],
    ["isis", "exact", "abusive"],
]

# Pilot plan = generous on purpose (ADR-0019): the pilot's job is to learn what shops use, and
# charging only starts in Sprint 13. `free` holds the PRD-based eventual free tier and is NOT assigned.
PILOT = {
    "staff.members_max": 10,
    "shop.photos_max": 10,
    "shop.categories_max": 10,
    "catalog.items_max": 100,
    "quotes.monthly_limit": 50,
    "search.priority_boost": False,
}
FREE = {
    "staff.members_max": 3,
    "shop.photos_max": 6,
    "shop.categories_max": 8,
    "catalog.items_max": 25,
    "quotes.monthly_limit": 3,
    "search.priority_boost": False,
}
OLD_FREE_QUOTES = 10


def _array(items: list[str]) -> str:
    return ", ".join("'" + i + "'" for i in items)


def _set_slug_check(names: list[str]) -> None:
    op.execute("ALTER TABLE businesses DROP CONSTRAINT IF EXISTS ck_businesses_slug_reserved")
    op.execute(
        "ALTER TABLE businesses ADD CONSTRAINT ck_businesses_slug_reserved CHECK "
        f"(slug <> ALL (ARRAY[{_array(names)}]) AND slug NOT LIKE 'rekebo%')"
    )


def _move_businesses(from_code: str, to_code: str) -> None:
    # The migrator owns the table and FORCE RLS applies to owners, so lift it for this one statement.
    op.execute("ALTER TABLE businesses NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "UPDATE businesses SET plan_id = (SELECT id FROM plans WHERE code = '" + to_code + "') "
        "WHERE plan_id = (SELECT id FROM plans WHERE code = '" + from_code + "')"
    )
    op.execute("ALTER TABLE businesses FORCE ROW LEVEL SECURITY")


def upgrade() -> None:
    op.create_table(
        "reserved_slug_terms",
        sa.Column("term", sa.String(length=32), nullable=False),
        sa.Column("match", sa.String(length=10), nullable=False),
        sa.Column("category", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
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
            "category IN ('brand','government','trust_badge','abusive','other')",
            name=op.f("ck_reserved_slug_terms_category"),
        ),
        sa.CheckConstraint(
            "match IN ('exact','prefix','contains')", name=op.f("ck_reserved_slug_terms_match")
        ),
        sa.CheckConstraint("term ~ '^[a-z0-9-]{2,32}$'", name=op.f("ck_reserved_slug_terms_term")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reserved_slug_terms")),
    )
    op.create_index(
        "uq_reserved_slug_terms_term_match", "reserved_slug_terms", ["term", "match"], unique=True
    )
    op.add_column("admin_areas", sa.Column("nisr_id", sa.String(length=20), nullable=True))
    op.create_index(
        "ix_admin_areas_geom", "admin_areas", ["geom"], unique=False, postgresql_using="gist"
    )
    op.create_index(
        "uq_admin_areas_nisr_id",
        "admin_areas",
        ["nisr_id"],
        unique=True,
        postgresql_where=sa.text("nisr_id IS NOT NULL"),
    )
    op.add_column(
        "businesses", sa.Column("slug_changed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "businesses", sa.Column("qr_kit_requested_at", sa.DateTime(timezone=True), nullable=True)
    )

    # --- slug policy: hard-reserved names stay in the CHECK, the rest become editable data
    _set_slug_check(HARD_RESERVED)
    terms = sa.table(
        "reserved_slug_terms",
        sa.column("id", sa.UUID()),
        sa.column("term", sa.String()),
        sa.column("match", sa.String()),
        sa.column("category", sa.String()),
        sa.column("note", sa.Text()),
    )
    op.bulk_insert(
        terms,
        [
            {
                "id": uuid7(),
                "term": t,
                "match": m,
                "category": c,
                "note": "starter list - replace with the reviewed multi-language list"
                if c == "abusive"
                else None,
            }
            for t, m, c in STARTER_TERMS
        ],
    )
    op.execute("REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON reserved_slug_terms FROM rekebo_app")

    # --- plans: `pilot` (default, generous) and `free` (eventual tier, PRD-based, unassigned)
    plans = sa.table(
        "plans",
        sa.column("id", sa.UUID()),
        sa.column("code", sa.String()),
        sa.column("price", sa.BigInteger()),
        sa.column("currency", sa.String()),
        sa.column("interval", sa.String()),
    )
    caps = sa.table(
        "plan_capabilities",
        sa.column("id", sa.UUID()),
        sa.column("plan_id", sa.UUID()),
        sa.column("capability", sa.String()),
        sa.column("value", postgresql.JSONB()),
    )
    pilot_id = uuid7()
    op.bulk_insert(
        plans,
        [{"id": pilot_id, "code": "pilot", "price": 0, "currency": "RWF", "interval": "month"}],
    )
    op.bulk_insert(
        caps,
        [
            {"id": uuid7(), "plan_id": pilot_id, "capability": k, "value": v}
            for k, v in PILOT.items()
        ],
    )
    for key, value in FREE.items():
        op.execute(
            sa.text(
                "UPDATE plan_capabilities SET value = CAST(:v AS jsonb) WHERE capability = :c "
                "AND plan_id = (SELECT id FROM plans WHERE code = 'free')"
            ).bindparams(v=__import__("json").dumps(value), c=key)
        )
    _move_businesses("free", "pilot")


def downgrade() -> None:
    _move_businesses("pilot", "free")
    op.execute(
        "DELETE FROM plan_capabilities WHERE plan_id = (SELECT id FROM plans WHERE code = 'pilot')"
    )
    op.execute("DELETE FROM plans WHERE code = 'pilot'")
    op.execute(
        sa.text(
            "UPDATE plan_capabilities SET value = CAST(:v AS jsonb) WHERE capability = 'quotes.monthly_limit' "
            "AND plan_id = (SELECT id FROM plans WHERE code = 'free')"
        ).bindparams(v=str(OLD_FREE_QUOTES))
    )
    _set_slug_check(sorted(set(HARD_RESERVED) | set(OLD_EXTRA)))
    op.drop_column("businesses", "qr_kit_requested_at")
    op.drop_column("businesses", "slug_changed_at")
    op.drop_index(
        "uq_admin_areas_nisr_id",
        table_name="admin_areas",
        postgresql_where=sa.text("nisr_id IS NOT NULL"),
    )
    op.drop_index("ix_admin_areas_geom", table_name="admin_areas", postgresql_using="gist")
    op.drop_column("admin_areas", "nisr_id")
    op.drop_index("uq_reserved_slug_terms_term_match", table_name="reserved_slug_terms")
    op.drop_table("reserved_slug_terms")
