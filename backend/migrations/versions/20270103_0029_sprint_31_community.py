"""sprint 31: repair stories, public questions, marks, views, blocks, reports (expand only)

Revision ID: 0029
Revises: 0028
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
ME = "user_id = NULLIF(current_setting('app.user_id', true), '')::uuid"
MINE = "business_id = NULLIF(current_setting('app.business_id', true), '')::uuid"
OLD_PURPOSES = (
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
    "arrival_photo",
)

DDL = """
CREATE TABLE repair_stories (
  id uuid PRIMARY KEY,
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  ticket_id uuid NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
  customer_ref varchar(80) NOT NULL,
  author_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  category_id uuid NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
  title varchar(100) NOT NULL,
  body varchar(600) NOT NULL DEFAULT '',
  lang varchar(2) NOT NULL,
  before_media_id uuid NOT NULL,
  after_media_id uuid NOT NULL,
  before_photo_id uuid,
  after_photo_id uuid,
  status varchar(16) NOT NULL DEFAULT 'awaiting_consent',
  consent_version varchar(20),
  consent_lang varchar(2),
  consent_hash varchar(64),
  consent_ip_hash varchar(128),
  consented_at timestamptz,
  published_at timestamptz,
  ended_at timestamptz,
  hidden_reason varchar(200),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_repair_stories_status CHECK
    (status IN ('awaiting_consent','published','declined','withdrawn','hidden','removed')),
  CONSTRAINT ck_repair_stories_lang CHECK
    (lang IN ('rw','en','fr')),
  CONSTRAINT ck_repair_stories_title CHECK
    (char_length(title) >= 3),
  CONSTRAINT ck_repair_stories_two_photos CHECK
    (before_media_id <> after_media_id),
  CONSTRAINT ck_repair_stories_consented CHECK
    (status <> 'published' OR (consented_at IS NOT NULL AND before_photo_id IS NOT NULL
     AND after_photo_id IS NOT NULL))
);
CREATE UNIQUE INDEX uq_repair_stories_ticket ON repair_stories (ticket_id);
CREATE INDEX ix_repair_stories_business ON repair_stories (business_id, created_at, id);
CREATE INDEX ix_repair_stories_customer ON repair_stories (customer_ref, created_at);
CREATE INDEX ix_repair_stories_live ON repair_stories (published_at, id) WHERE status = 'published';
CREATE TABLE qa_questions (
  id uuid PRIMARY KEY,
  subject_kind varchar(8) NOT NULL,
  subject_id uuid NOT NULL,
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
  author_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  body varchar(400) NOT NULL,
  status varchar(10) NOT NULL DEFAULT 'published',
  answer_body varchar(600),
  answer_hidden boolean NOT NULL DEFAULT false,
  answered_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  answered_at timestamptz,
  hidden_reason varchar(200),
  ended_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_qa_questions_subject_kind CHECK
    (subject_kind IN ('post','arrival','story')),
  CONSTRAINT ck_qa_questions_status CHECK
    (status IN ('published','hidden','removed')),
  CONSTRAINT ck_qa_questions_body CHECK
    (char_length(body) >= 3)
);
CREATE INDEX ix_qa_questions_subject ON qa_questions (subject_kind, subject_id, created_at);
CREATE INDEX ix_qa_questions_business ON qa_questions (business_id, created_at, id);
CREATE INDEX ix_qa_questions_author ON qa_questions (author_user_id, created_at);
CREATE TABLE content_marks (
  id uuid PRIMARY KEY,
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  subject_kind varchar(8) NOT NULL,
  subject_id uuid NOT NULL,
  kind varchar(8) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_content_marks_subject_kind CHECK
    (subject_kind IN ('post','arrival','story')),
  CONSTRAINT ck_content_marks_kind CHECK
    (kind IN ('saved','helpful'))
);
CREATE UNIQUE INDEX uq_content_marks ON content_marks (user_id, subject_kind, subject_id, kind);
CREATE INDEX ix_content_marks_subject ON content_marks (subject_kind, subject_id, kind);
CREATE TABLE content_view_counts (
  id uuid PRIMARY KEY,
  subject_kind varchar(8) NOT NULL,
  subject_id uuid NOT NULL,
  views integer NOT NULL DEFAULT 0,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_content_view_counts_subject_kind CHECK
    (subject_kind IN ('post','arrival','story'))
);
CREATE UNIQUE INDEX uq_content_view_counts ON content_view_counts (subject_kind, subject_id);
CREATE TABLE content_view_seen (
  id uuid PRIMARY KEY,
  subject_kind varchar(8) NOT NULL,
  subject_id uuid NOT NULL,
  day date NOT NULL,
  visitor varchar(64) NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_content_view_seen ON content_view_seen (subject_kind, subject_id, day, visitor);
CREATE INDEX ix_content_view_seen_day ON content_view_seen (day);
CREATE TABLE community_blocks (
  id uuid PRIMARY KEY,
  user_id uuid REFERENCES users(id) ON DELETE CASCADE,
  business_id uuid REFERENCES businesses(id) ON DELETE CASCADE,
  blocked_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  note varchar(80) NOT NULL DEFAULT '',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_community_blocks_one_blocker CHECK
    (num_nonnulls(user_id, business_id) = 1)
);
CREATE UNIQUE INDEX uq_community_blocks_user ON community_blocks (user_id, blocked_user_id)
  WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX uq_community_blocks_shop ON community_blocks (business_id, blocked_user_id)
  WHERE business_id IS NOT NULL;
CREATE TABLE community_reports (
  id uuid PRIMARY KEY,
  target_kind varchar(8) NOT NULL,
  target_id uuid NOT NULL,
  reporter_user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reason varchar(20) NOT NULL,
  acknowledged_at timestamptz NOT NULL,
  resolved_at timestamptz,
  resolution varchar(10),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT ck_community_reports_target_kind CHECK
    (target_kind IN ('question','answer','story')),
  CONSTRAINT ck_community_reports_reason CHECK
    (reason IN ('spam','scam','offensive','not_true','personal_data','other'))
);
CREATE UNIQUE INDEX uq_community_reports
  ON community_reports (target_kind, target_id, reporter_user_id);
CREATE INDEX ix_community_reports_open ON community_reports (created_at) WHERE resolved_at IS NULL
"""

TABLES = (
    "repair_stories",
    "qa_questions",
    "content_marks",
    "content_view_counts",
    "content_view_seen",
    "community_blocks",
    "community_reports",
)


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


def _slug_check(extra_excluded: frozenset[str] = frozenset()) -> None:
    """`/stories` is now a web route, so no shop may take it as its address."""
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
    _purposes((*OLD_PURPOSES, "story_photo"))
    for statement in DDL.split(";"):
        op.execute(statement)
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
        _policy(table, "system", SYSTEM)
    for table in ("repair_stories", "qa_questions", "community_blocks"):
        _policy(table, "shop", MINE)
    for table in ("content_marks", "community_blocks"):
        _policy(table, "owner", ME)


def downgrade() -> None:
    _slug_check(frozenset({"stories"}))
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DELETE FROM media_assets WHERE purpose = 'story_photo'")
    _purposes(OLD_PURPOSES)
