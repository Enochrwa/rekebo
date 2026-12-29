"""sprint 22: Cheki - inspectors, checklists, inspections, reports, fee split (expand only)

Revision ID: 0024
Revises: 0023
"""

import json
import uuid
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = (
    "inspectors",
    "inspection_checklists",
    "inspections",
    "inspection_reports",
    "inspection_complaints",
    "inspector_audits",
    "cheki_remittances",
)
CHECKLISTS = Path(__file__).parents[2] / "app/modules/inspections/service/checklists.json"

DDL = """
CREATE TABLE inspectors (
  id uuid PRIMARY KEY,
  user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  public_code varchar(12) NOT NULL UNIQUE,
  display_name varchar(80) NOT NULL,
  contact_phone varchar(16),
  bio varchar(600) NOT NULL DEFAULT '',
  experience_years integer NOT NULL CHECK (experience_years BETWEEN 0 AND 60),
  district_id uuid NOT NULL REFERENCES admin_areas(id) ON DELETE RESTRICT,
  category_ids uuid[] NOT NULL CHECK (cardinality(category_ids) BETWEEN 1 AND 8),
  status varchar(10) NOT NULL DEFAULT 'applied'
    CHECK (status IN ('applied','approved','suspended','rejected')),
  status_note varchar(300) NOT NULL DEFAULT '',
  accepting boolean NOT NULL DEFAULT true,
  conduct_version integer NOT NULL,
  conduct_accepted_at timestamptz NOT NULL,
  approved_at timestamptz,
  certified_until timestamptz,
  decided_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_inspectors_user ON inspectors (user_id) WHERE user_id IS NOT NULL;
CREATE TABLE inspection_checklists (
  id uuid PRIMARY KEY,
  kind varchar(10) NOT NULL CHECK (kind IN ('phone','computer','tv','generic')),
  version integer NOT NULL,
  items jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (kind, version)
);
CREATE TABLE inspections (
  id uuid PRIMARY KEY,
  requester_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  subject varchar(8) NOT NULL CHECK (subject IN ('listing','device')),
  listing_id uuid REFERENCES device_listings(id) ON DELETE SET NULL,
  device_id uuid REFERENCES devices(id) ON DELETE SET NULL,
  subject_fingerprint varchar(64) NOT NULL,
  category_id uuid NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
  district_id uuid NOT NULL REFERENCES admin_areas(id) ON DELETE RESTRICT,
  title varchar(120) NOT NULL,
  note varchar(300) NOT NULL DEFAULT '',
  contact_phone varchar(16),
  status varchar(10) NOT NULL DEFAULT 'requested'
    CHECK (status IN ('requested','accepted','completed','cancelled','expired')),
  inspector_id uuid REFERENCES inspectors(id) ON DELETE SET NULL,
  checklist_id uuid NOT NULL REFERENCES inspection_checklists(id) ON DELETE RESTRICT,
  fee bigint NOT NULL CHECK (fee > 0),
  platform_fee bigint NOT NULL CHECK (platform_fee >= 0 AND platform_fee <= fee),
  currency varchar(3) NOT NULL DEFAULT 'RWF',
  payment_method varchar(5) CHECK (payment_method IN ('momo','cash')),
  payment_ref varchar(40),
  expires_at timestamptz NOT NULL,
  accepted_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_inspections_requester ON inspections (requester_user_id, id);
CREATE INDEX ix_inspections_inspector ON inspections (inspector_id, status);
CREATE INDEX ix_inspections_open ON inspections (status, district_id);
CREATE INDEX ix_inspections_listing ON inspections (listing_id);
CREATE TABLE inspection_reports (
  id uuid PRIMARY KEY,
  inspection_id uuid NOT NULL UNIQUE REFERENCES inspections(id) ON DELETE CASCADE,
  inspector_id uuid NOT NULL REFERENCES inspectors(id) ON DELETE RESTRICT,
  public_code varchar(12) NOT NULL UNIQUE,
  answers jsonb NOT NULL,
  identity_match boolean NOT NULL,
  grade varchar(1) NOT NULL CHECK (grade IN ('a','b','c','d')),
  result varchar(10) NOT NULL CHECK (result IN ('pass','attention','fail')),
  summary varchar(600) NOT NULL DEFAULT '',
  sha256 bytea NOT NULL,
  created_at timestamptz NOT NULL
);
CREATE TABLE inspection_complaints (
  id uuid PRIMARY KEY,
  inspection_id uuid NOT NULL UNIQUE REFERENCES inspections(id) ON DELETE CASCADE,
  reason varchar(12) NOT NULL CHECK (reason IN ('wrong_result','no_show','conduct','payment')),
  detail varchar(600) NOT NULL DEFAULT '',
  status varchar(10) NOT NULL DEFAULT 'open' CHECK (status IN ('open','upheld','rejected')),
  decision_note varchar(300) NOT NULL DEFAULT '',
  decided_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  decided_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE inspector_audits (
  id uuid PRIMARY KEY,
  inspector_id uuid NOT NULL REFERENCES inspectors(id) ON DELETE CASCADE,
  inspection_id uuid NOT NULL UNIQUE REFERENCES inspections(id) ON DELETE CASCADE,
  verdict varchar(6) NOT NULL CHECK (verdict IN ('passed','failed')),
  note varchar(300) NOT NULL DEFAULT '',
  auditor_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL
);
CREATE TABLE cheki_remittances (
  id uuid PRIMARY KEY,
  inspector_id uuid NOT NULL REFERENCES inspectors(id) ON DELETE RESTRICT,
  amount bigint NOT NULL CHECK (amount > 0),
  currency varchar(3) NOT NULL,
  reference varchar(40) NOT NULL UNIQUE,
  recorded_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL
)
"""


def _slug_check(extra_excluded: frozenset[str] = frozenset()) -> None:
    """`/cheki` is now a web route, so no shop may take it as its address."""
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
    for statement in DDL.split(";"):
        op.execute(statement)
    insert = sa.text(
        "INSERT INTO inspection_checklists (id, kind, version, items) "
        "VALUES (:id, :kind, 1, CAST(:items AS jsonb))"
    )
    # Seeded before row security is forced on the table.
    for kind, items in json.loads(CHECKLISTS.read_text(encoding="utf-8")).items():
        op.get_bind().execute(
            insert, {"id": uuid.uuid4(), "kind": kind, "items": json.dumps(items)}
        )
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")
    op.execute(
        "CREATE FUNCTION rk_cheki_report_frozen() RETURNS trigger LANGUAGE plpgsql AS "
        "$$ BEGIN RAISE EXCEPTION 'inspection reports are immutable'; END $$"
    )
    op.execute(
        "CREATE TRIGGER inspection_reports_frozen BEFORE UPDATE OR DELETE ON inspection_reports "
        "FOR EACH ROW EXECUTE FUNCTION rk_cheki_report_frozen()"
    )
    op.execute("REVOKE UPDATE, DELETE ON inspection_reports FROM rekebo_app")


def downgrade() -> None:
    _slug_check(frozenset({"cheki"}))
    for table in reversed(TABLES):
        op.drop_table(table)
    op.execute("DROP FUNCTION rk_cheki_report_frozen()")
