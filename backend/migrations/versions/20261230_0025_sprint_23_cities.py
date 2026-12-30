"""sprint 23: agent payouts, city plans, replica heartbeat, inspection photos (expand only)

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | Sequence[str] | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
TABLES = ("agent_payouts", "agent_earnings", "city_plans")
PURPOSES = (
    "shop_logo",
    "shop_cover",
    "shop_photo",
    "request_photo",
    "evidence",
    "message_photo",
    "receipt",
    "listing_photo",
)

DDL = """
CREATE TABLE agent_payouts (
  id uuid PRIMARY KEY,
  agent_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  amount bigint NOT NULL CHECK (amount >= 0),
  currency varchar(3) NOT NULL,
  shops integer NOT NULL CHECK (shops >= 0),
  status varchar(10) NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending','approved','paid','cancelled')),
  reference varchar(40) UNIQUE,
  approved_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  approved_at timestamptz,
  paid_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  paid_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_agent_payouts_agent ON agent_payouts (agent_user_id, id);
CREATE INDEX ix_agent_payouts_status ON agent_payouts (status, id);
CREATE TABLE agent_earnings (
  id uuid PRIMARY KEY,
  agent_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  shop_id uuid NOT NULL REFERENCES businesses(id) ON DELETE RESTRICT,
  amount bigint NOT NULL CHECK (amount > 0),
  currency varchar(3) NOT NULL,
  status varchar(8) NOT NULL DEFAULT 'accrued' CHECK (status IN ('accrued','batched','paid','void')),
  payout_id uuid REFERENCES agent_payouts(id) ON DELETE RESTRICT,
  accrued_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX uq_agent_earnings_shop ON agent_earnings (shop_id) WHERE status <> 'void';
CREATE INDEX ix_agent_earnings_agent ON agent_earnings (agent_user_id, id);
CREATE TABLE city_plans (
  id uuid PRIMARY KEY,
  district_id uuid NOT NULL UNIQUE REFERENCES admin_areas(id) ON DELETE CASCADE,
  stage varchar(8) NOT NULL CHECK (stage IN ('planned','pilot','live')),
  shop_target integer NOT NULL CHECK (shop_target BETWEEN 0 AND 100000),
  updated_by_user_id uuid REFERENCES users(id) ON DELETE SET NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE replica_heartbeat (
  id smallint PRIMARY KEY CHECK (id = 1),
  at timestamptz NOT NULL
)
"""


def _purposes(values: tuple[str, ...]) -> None:
    listed = ", ".join(f"'{v}'" for v in values)
    op.execute("ALTER TABLE media_assets DROP CONSTRAINT ck_media_assets_purpose")
    op.execute(
        "ALTER TABLE media_assets ADD CONSTRAINT ck_media_assets_purpose "
        f"CHECK (purpose IN ({listed}))"
    )


def upgrade() -> None:
    _purposes((*PURPOSES, "inspection_photo"))
    op.execute(
        "ALTER TABLE inspection_reports ADD COLUMN photo_media_ids uuid[] NOT NULL DEFAULT '{}'"
    )
    for statement in DDL.split(";"):
        op.execute(statement)
    op.execute("INSERT INTO replica_heartbeat (id, at) VALUES (1, now())")
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")


def downgrade() -> None:
    for table in ("replica_heartbeat", "city_plans", "agent_earnings", "agent_payouts"):
        op.drop_table(table)
    op.execute("ALTER TABLE inspection_reports DROP COLUMN photo_media_ids")
    op.execute("DELETE FROM media_assets WHERE purpose = 'inspection_photo'")
    _purposes(PURPOSES)
