"""sprint 30: new arrivals, saved items, drop reminders, alerts; footwear and clothing (expand only)

Revision ID: 0028
Revises: 0027
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
ME = "user_id = NULLIF(current_setting('app.user_id', true), '')::uuid"
MINE = "business_id = NULLIF(current_setting('app.business_id', true), '')::uuid"
PURPOSES = (
    "shop_logo",
    "shop_cover",
    "shop_photo",
    "request_photo",
    "evidence",
    "message_photo",
    "receipt",
    "listing_photo",
    "inspection_photo",
    "post_photo",
)
TABLES = (
    "arrivals",
    "arrival_watches",
    "arrival_preferences",
    "arrival_alerts",
    "arrival_reports",
)

# Categories are data (S30-02): (slug, en, fr, rw, children).
GROUPS = (
    (
        "footwear",
        "Shoes",
        "Chaussures",
        "Inkweto",
        (
            ("sneakers", "Sneakers", "Baskets", "Inkweto za siporo"),
            ("formal-shoes", "Formal shoes", "Chaussures habillées", "[rw-todo] Formal shoes"),
            ("sandals-boots", "Sandals and boots", "Sandales et bottes", "Sandali na bote"),
        ),
    ),
    (
        "clothing",
        "Clothing",
        "Vêtements",
        "Imyenda",
        (
            ("mens-clothing", "Men's clothing", "Vêtements homme", "Imyenda y'abagabo"),
            ("womens-clothing", "Women's clothing", "Vêtements femme", "Imyenda y'abagore"),
            ("childrens-clothing", "Children's clothing", "Vêtements enfant", "Imyenda y'abana"),
        ),
    ),
)

DDL = """
CREATE TABLE arrivals (
  id uuid PRIMARY KEY,
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  author_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  category_id uuid NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
  device_model_id uuid REFERENCES device_models(id) ON DELETE RESTRICT,
  title varchar(120) NOT NULL,
  description varchar(800) NOT NULL DEFAULT '',
  lang varchar(2) NOT NULL,
  condition varchar(12) NOT NULL,
  price bigint NOT NULL,
  lowest_price bigint NOT NULL,
  previous_price bigint,
  currency varchar(3) NOT NULL DEFAULT 'RWF',
  quantity integer NOT NULL,
  sizes varchar(12)[] NOT NULL DEFAULT '{}',
  photo_ids uuid[] NOT NULL,
  status varchar(10) NOT NULL DEFAULT 'published',
  released_at timestamptz NOT NULL,
  is_drop boolean NOT NULL DEFAULT false,
  announced_at timestamptz,
  ended_at timestamptz,
  hidden_reason varchar(200),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_arrivals_condition CHECK (condition IN ('new','refurbished','used')),
  CONSTRAINT ck_arrivals_status CHECK (status IN ('published','removed','hidden')),
  CONSTRAINT ck_arrivals_lang CHECK (lang IN ('rw','en','fr')),
  CONSTRAINT ck_arrivals_title CHECK (char_length(title) >= 3),
  CONSTRAINT ck_arrivals_price CHECK (price > 0),
  CONSTRAINT ck_arrivals_lowest_price CHECK (lowest_price > 0 AND lowest_price <= price),
  CONSTRAINT ck_arrivals_previous_price CHECK (previous_price > price),
  CONSTRAINT ck_arrivals_quantity CHECK (quantity >= 0),
  CONSTRAINT ck_arrivals_photo_ids CHECK (cardinality(photo_ids) BETWEEN 1 AND 4),
  CONSTRAINT ck_arrivals_sizes CHECK (cardinality(sizes) <= 20)
);
CREATE INDEX ix_arrivals_business ON arrivals (business_id, released_at, id);
CREATE INDEX ix_arrivals_live ON arrivals (released_at, id) WHERE status = 'published';
CREATE TABLE arrival_watches (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  arrival_id uuid NOT NULL REFERENCES arrivals(id) ON DELETE CASCADE,
  kind varchar(10) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_arrival_watches_kind CHECK (kind IN ('saved','reminder'))
);
CREATE UNIQUE INDEX uq_arrival_watches ON arrival_watches (user_id, arrival_id, kind);
CREATE INDEX ix_arrival_watches_arrival ON arrival_watches (arrival_id, kind, user_id);
CREATE TABLE arrival_preferences (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  follow_alerts boolean NOT NULL DEFAULT true,
  push_new boolean NOT NULL DEFAULT false,
  upgrade_suggestions boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_arrival_preferences_user ON arrival_preferences (user_id);
CREATE TABLE arrival_alerts (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  arrival_id uuid NOT NULL REFERENCES arrivals(id) ON DELETE CASCADE,
  reason varchar(12) NOT NULL,
  sent_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_arrival_alerts_reason CHECK
    (reason IN ('new','drop','restock','price_drop','upgrade'))
);
CREATE INDEX ix_arrival_alerts_user ON arrival_alerts (user_id, created_at);
CREATE INDEX ix_arrival_alerts_arrival ON arrival_alerts (arrival_id, user_id, reason);
CREATE TABLE arrival_reports (
  id uuid PRIMARY KEY,
  arrival_id uuid NOT NULL REFERENCES arrivals(id) ON DELETE CASCADE,
  reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reason varchar(20) NOT NULL,
  resolved_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_arrival_reports_reason CHECK
    (reason IN ('spam','scam','offensive','not_true','other'))
);
CREATE UNIQUE INDEX uq_arrival_reports_reporter ON arrival_reports (arrival_id, reporter_user_id);
CREATE INDEX ix_arrival_reports_open ON arrival_reports (created_at) WHERE resolved_at IS NULL
"""


def _purposes(values: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{v}'" for v in values)
    op.execute("ALTER TABLE media_assets DROP CONSTRAINT ck_media_assets_purpose")
    op.execute(
        "ALTER TABLE media_assets ADD CONSTRAINT ck_media_assets_purpose "
        f"CHECK (purpose IN ({listed}))"
    )


def _policy(table: str, name: str, using: str) -> None:
    op.execute(
        f"CREATE POLICY {table}_{name} ON {table} FOR ALL USING ({using}) WITH CHECK ({using})"
    )


def _category(slug: str, en: str, fr: str, rw: str, order: int, parent: str | None) -> None:
    op.execute(
        sa.text(
            "INSERT INTO categories (id, parent_id, kind, slug, names, sort_order) VALUES "
            "(gen_random_uuid(), (SELECT id FROM categories WHERE slug = :parent), 'product', "
            ":slug, CAST(:names AS jsonb), :order) ON CONFLICT (slug) DO NOTHING"
        ).bindparams(
            parent=parent,
            slug=slug,
            names=json.dumps({"en": en, "fr": fr, "rw": rw}, ensure_ascii=False),
            order=order,
        )
    )


def _slug_check(extra_excluded: frozenset[str] = frozenset()) -> None:
    """`/arrivals` is now a web route, so no shop may take it as its address."""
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
    _purposes((*PURPOSES, "arrival_photo"))
    for statement in DDL.split(";"):
        op.execute(statement)
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
        _policy(table, "system", SYSTEM)
    _policy("arrivals", "shop", MINE)
    _policy("arrival_watches", "owner", ME)
    _policy("arrival_preferences", "owner", ME)
    for i, (slug, en, fr, rw, children) in enumerate(GROUPS):
        _category(slug, en, fr, rw, 100 + i, None)
        for j, child in enumerate(children):
            _category(*child, j, slug)


def downgrade() -> None:
    _slug_check(frozenset({"arrivals"}))
    for table in reversed(TABLES):
        op.drop_table(table)
    for slug, *_, children in GROUPS:
        for child, *_rest in children:
            op.execute(sa.text("DELETE FROM categories WHERE slug = :s").bindparams(s=child))
        op.execute(sa.text("DELETE FROM categories WHERE slug = :s").bindparams(s=slug))
    op.execute("DELETE FROM media_assets WHERE purpose = 'arrival_photo'")
    _purposes(PURPOSES)
