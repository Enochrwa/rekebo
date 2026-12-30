"""sprint 24: Sauti pilot measurements and the voice consent purpose (expand only)

Revision ID: 0026
Revises: 0025
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | Sequence[str] | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SYSTEM = "app_has_role('system')"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE voice_attempts (
          id uuid PRIMARY KEY,
          user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
          language varchar(2) NOT NULL CHECK (language IN ('rw','en','fr')),
          provider varchar(20) NOT NULL,
          status varchar(10) NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending','ok','no_speech','failed')),
          audio_bytes integer NOT NULL CHECK (audio_bytes > 0),
          latency_ms integer,
          found text[] NOT NULL DEFAULT '{}',
          corrected text[],
          submitted_at timestamptz,
          created_at timestamptz NOT NULL DEFAULT now(),
          updated_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX ix_voice_attempts_user ON voice_attempts (user_id, created_at)")
    op.execute("CREATE INDEX ix_voice_attempts_created ON voice_attempts (created_at)")
    op.execute("ALTER TABLE voice_attempts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE voice_attempts FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY voice_attempts_system ON voice_attempts FOR ALL "
        f"USING ({SYSTEM}) WITH CHECK ({SYSTEM})"
    )
    op.execute("REVOKE TRUNCATE ON voice_attempts FROM rekebo_app")
    op.execute(
        "INSERT INTO privacy_notice_versions (id, purpose, version, required, effective_from) "
        "VALUES (gen_random_uuid(), 'voice_processing', 1, false, '2026-12-01T00:00:00Z')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM consents WHERE purpose = 'voice_processing'")
    op.execute("DELETE FROM privacy_notice_versions WHERE purpose = 'voice_processing'")
    op.drop_table("voice_attempts")
