"""sprint 12: model profiles, guided health checks, reminders (expand only)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-22 09:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"
MINE = "owner_ref = app_customer_ref()"


def _ts(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _fk(table: str, column: str, target: str, ondelete: str = "CASCADE") -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column],
        [f"{target}.id"],
        name=op.f(f"fk_{table}_{column}_{target}"),
        ondelete=ondelete,
    )


def _list(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, postgresql.JSONB(), server_default="[]", nullable=False)


def upgrade() -> None:
    t = "device_model_profiles"
    op.create_table(
        t,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("model_id", sa.UUID(), nullable=False),
        sa.Column("slug", sa.String(110), nullable=False),
        sa.Column("status", sa.String(10), server_default="draft", nullable=False),
        sa.Column("truth_label", sa.String(12), nullable=False),
        sa.Column("source_note", sa.String(200)),
        sa.Column("release_year", sa.Integer()),
        sa.Column("support_until", sa.Date()),
        _list("specs"),
        _list("strengths"),
        _list("limits"),
        _list("common_issues"),
        _list("care_tips"),
        sa.Column("updated_by", sa.UUID()),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.CheckConstraint("status IN ('draft', 'published')", name=op.f(f"ck_{t}_status")),
        sa.CheckConstraint(
            "truth_label IN ('manufacturer', 'reported', 'estimated')",
            name=op.f(f"ck_{t}_truth_label"),
        ),
        sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f(f"ck_{t}_slug")),
        sa.CheckConstraint(
            "truth_label <> 'manufacturer' OR source_note IS NOT NULL", name=op.f(f"ck_{t}_source")
        ),
        _fk(t, "model_id", "device_models"),
        _fk(t, "updated_by", "users", "SET NULL"),
    )
    op.create_index(f"uq_{t}_model", t, ["model_id"], unique=True)
    op.create_index(f"uq_{t}_slug", t, ["slug"], unique=True)

    t = "health_checks"
    op.create_table(
        t,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=False),
        sa.Column("owner_ref", sa.String(80), nullable=False),
        sa.Column("answers", postgresql.JSONB(), nullable=False),
        sa.Column("findings", postgresql.JSONB(), nullable=False),
        sa.Column("overall", sa.String(5), nullable=False),
        sa.Column("screenshot_media_id", sa.UUID()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.CheckConstraint("overall IN ('good', 'watch', 'act')", name=op.f(f"ck_{t}_overall")),
        _fk(t, "device_id", "devices"),
        _fk(t, "screenshot_media_id", "media_assets", "SET NULL"),
    )
    op.create_index("ix_health_checks_device", t, ["device_id", "created_at"])

    t = "reminder_prefs"
    op.create_table(
        t,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("warranty", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("battery", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("battery_interval_days", sa.Integer(), server_default="90", nullable=False),
        sa.Column("warranty_lead_days", sa.Integer(), server_default="14", nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.CheckConstraint(
            "battery_interval_days BETWEEN 30 AND 365", name=op.f(f"ck_{t}_interval")
        ),
        sa.CheckConstraint("warranty_lead_days BETWEEN 1 AND 60", name=op.f(f"ck_{t}_lead")),
        _fk(t, "user_id", "users"),
    )
    op.create_index("uq_reminder_prefs_user", t, ["user_id"], unique=True)

    t = "reminders"
    op.create_table(
        t,
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("owner_ref", sa.String(80), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("source_ref", sa.String(40), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_on", sa.Date()),
        sa.Column("status", sa.String(10), server_default="scheduled", nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{t}")),
        sa.CheckConstraint(
            "kind IN ('warranty_expiry', 'battery_check')", name=op.f(f"ck_{t}_kind")
        ),
        sa.CheckConstraint(
            "status IN ('scheduled', 'sent', 'dismissed', 'cancelled')",
            name=op.f(f"ck_{t}_status"),
        ),
        _fk(t, "device_id", "devices"),
        _fk(t, "user_id", "users"),
    )
    op.create_index(
        "uq_reminders_source", t, ["device_id", "owner_ref", "kind", "source_ref"], unique=True
    )
    op.create_index("ix_reminders_due", t, ["status", "due_at"])
    op.create_index("ix_reminders_owner", t, ["owner_ref", "due_at"])

    # Private rows: only the platform writes; a person may read their own.
    for table, mine in (
        ("health_checks", MINE),
        ("reminders", MINE),
        ("reminder_prefs", "user_id = app_user_id()"),
    ):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_system ON {table} FOR ALL "
            f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
        )
        op.execute(f"CREATE POLICY {table}_owner_read ON {table} FOR SELECT USING ({mine})")
        op.execute(f"REVOKE TRUNCATE ON {table} FROM rekebo_app")

    # Profiles: drafts are invisible outside the curation path.
    t = "device_model_profiles"
    op.execute(f"ALTER TABLE {t} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY {t}_system ON {t} FOR ALL USING ({SYSTEM}) WITH CHECK ({SYSTEM})")
    op.execute(f"CREATE POLICY {t}_published ON {t} FOR SELECT USING (status = 'published')")
    op.execute(f"REVOKE TRUNCATE ON {t} FROM rekebo_app")

    # Curators may add a missing model or retire one. Row security keeps that to the system path.
    op.execute("GRANT INSERT, UPDATE ON device_models TO rekebo_app")
    op.execute("ALTER TABLE device_models ENABLE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY device_models_read ON device_models FOR SELECT USING (true)")
    op.execute(
        "CREATE POLICY device_models_curate ON device_models FOR ALL "
        f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY device_models_curate ON device_models")
    op.execute("DROP POLICY device_models_read ON device_models")
    op.execute("ALTER TABLE device_models DISABLE ROW LEVEL SECURITY")
    op.execute("REVOKE INSERT, UPDATE ON device_models FROM rekebo_app")
    for table in ("reminders", "reminder_prefs", "health_checks", "device_model_profiles"):
        op.drop_table(table)
