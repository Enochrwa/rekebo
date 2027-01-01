"""sprint 29: follows, shop posts, marketing consent and promotions (expand only)

Revision ID: 0027
Revises: 0026
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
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
)

DDL = """
CREATE TABLE follows (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  target_kind varchar(12) NOT NULL,
  target_id uuid NOT NULL,
  promos_muted boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_follows_target_kind CHECK (target_kind IN ('shop','device_model','category'))
);
CREATE UNIQUE INDEX uq_follows_target ON follows (user_id, target_kind, target_id);
CREATE INDEX ix_follows_target ON follows (target_kind, target_id, user_id);
CREATE TABLE shop_posts (
  id uuid PRIMARY KEY,
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  author_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  kind varchar(8) NOT NULL,
  body varchar(800) NOT NULL,
  lang varchar(2) NOT NULL,
  category_id uuid REFERENCES categories(id) ON DELETE RESTRICT,
  device_model_id uuid REFERENCES device_models(id) ON DELETE RESTRICT,
  photo_ids uuid[] NOT NULL DEFAULT '{}',
  status varchar(10) NOT NULL DEFAULT 'published',
  published_at timestamptz NOT NULL,
  ended_at timestamptz,
  hidden_reason varchar(200),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_shop_posts_kind CHECK (kind IN ('update','offer')),
  CONSTRAINT ck_shop_posts_lang CHECK (lang IN ('rw','en','fr')),
  CONSTRAINT ck_shop_posts_status CHECK (status IN ('published','removed','hidden')),
  CONSTRAINT ck_shop_posts_body CHECK (char_length(body) >= 10),
  CONSTRAINT ck_shop_posts_photo_ids CHECK (cardinality(photo_ids) <= 4)
);
CREATE INDEX ix_shop_posts_business ON shop_posts (business_id, published_at, id);
CREATE INDEX ix_shop_posts_feed ON shop_posts (published_at, id) WHERE status = 'published';
CREATE TABLE post_reports (
  id uuid PRIMARY KEY,
  post_id uuid NOT NULL REFERENCES shop_posts(id) ON DELETE CASCADE,
  reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reason varchar(20) NOT NULL,
  resolved_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_post_reports_reason CHECK (reason IN ('spam','scam','offensive','not_true','other'))
);
CREATE UNIQUE INDEX uq_post_reports_reporter ON post_reports (post_id, reporter_user_id);
CREATE INDEX ix_post_reports_open ON post_reports (created_at) WHERE resolved_at IS NULL;
CREATE TABLE post_promotions (
  id uuid PRIMARY KEY,
  post_id uuid NOT NULL REFERENCES shop_posts(id) ON DELETE CASCADE,
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  requested_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  audience integer NOT NULL,
  queued integer NOT NULL DEFAULT 0,
  skipped integer NOT NULL DEFAULT 0,
  finished_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_post_promotions_post ON post_promotions (post_id);
CREATE INDEX ix_post_promotions_business ON post_promotions (business_id, created_at);
CREATE TABLE marketing_consents (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  phone_hash bytea NOT NULL,
  channel varchar(10) NOT NULL,
  night_allowed boolean NOT NULL DEFAULT false,
  wording_version smallint NOT NULL,
  wording_lang varchar(2) NOT NULL,
  wording_sha256 varchar(64) NOT NULL,
  source varchar(20) NOT NULL,
  ip_hash varchar(64),
  granted_at timestamptz NOT NULL,
  revoked_at timestamptz,
  revoke_source varchar(20),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_marketing_consents_channel CHECK (channel IN ('whatsapp','sms'))
);
CREATE UNIQUE INDEX uq_marketing_consents_active ON marketing_consents (user_id, channel)
  WHERE revoked_at IS NULL;
CREATE INDEX ix_marketing_consents_phone ON marketing_consents (phone_hash);
CREATE FUNCTION marketing_consents_only_revoke() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.revoked_at IS NOT NULL
     OR (to_jsonb(NEW) - 'revoked_at' - 'revoke_source' - 'updated_at')
        IS DISTINCT FROM (to_jsonb(OLD) - 'revoked_at' - 'revoke_source' - 'updated_at') THEN
    RAISE EXCEPTION 'marketing consent evidence can only be revoked, once';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER marketing_consents_immutable BEFORE UPDATE ON marketing_consents
  FOR EACH ROW EXECUTE FUNCTION marketing_consents_only_revoke()
"""


def _statements() -> list[str]:
    head, rest = DDL.split("CREATE FUNCTION", 1)
    function, trigger = rest.split("CREATE TRIGGER", 1)
    return [
        *(s for s in head.split(";") if s.strip()),
        "CREATE FUNCTION" + function.rstrip().rstrip(";"),
        "CREATE TRIGGER" + trigger,
    ]


def _purposes(values: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{v}'" for v in values)
    op.execute("ALTER TABLE media_assets DROP CONSTRAINT ck_media_assets_purpose")
    op.execute(
        "ALTER TABLE media_assets ADD CONSTRAINT ck_media_assets_purpose "
        f"CHECK (purpose IN ({listed}))"
    )


def _policy(table: str, name: str, using: str, command: str = "ALL") -> None:
    check = "" if command == "SELECT" else f" WITH CHECK ({using})"
    op.execute(f"CREATE POLICY {table}_{name} ON {table} FOR {command} USING ({using}){check}")


def upgrade() -> None:
    _purposes((*PURPOSES, "post_photo"))
    for statement in _statements():
        op.execute(statement)
    for table in ("follows", "shop_posts", "post_reports", "post_promotions"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        _policy(table, "system", SYSTEM)
    _policy("follows", "owner", ME)
    _policy("shop_posts", "shop", MINE)
    _policy("post_promotions", "shop", MINE, "SELECT")
    # Counts are written by the server only; a shop's own update is refused, not ignored.
    op.execute(
        "CREATE POLICY post_promotions_shop_no_write ON post_promotions FOR UPDATE "
        f"USING ({MINE}) WITH CHECK (false)"
    )
    # Consent is evidence: revoke it, never remove it.
    op.execute("REVOKE DELETE, TRUNCATE ON marketing_consents FROM rekebo_app")
    for table in ("follows", "shop_posts", "post_reports", "post_promotions"):
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")


def downgrade() -> None:
    for table in ("post_promotions", "post_reports", "shop_posts", "follows", "marketing_consents"):
        op.drop_table(table)
    op.execute("DROP FUNCTION marketing_consents_only_revoke()")
    op.execute("DELETE FROM media_assets WHERE purpose = 'post_photo'")
    _purposes(PURPOSES)
