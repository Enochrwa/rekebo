"""Baseline: extensions check, schema privileges, default grants for the app role.

Revision ID: 0001
Revises:
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Trusted extensions can be created by the database owner. PostGIS is NOT trusted:
    # it must be created by a superuser at provisioning (infra/docker/initdb, Ansible).
    for ext in ("pg_trgm", "unaccent", "btree_gist", "pgcrypto"):
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {ext}")
    op.execute(
        """
        DO $$ BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis') THEN
            RAISE EXCEPTION 'PostGIS extension missing: create it as superuser first';
          END IF;
        END $$;
        """
    )
    op.execute("REVOKE CREATE ON SCHEMA public FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA public TO rekebo_app, rekebo_admin")
    # Everything the migrator creates from now on is usable by the app role; RLS (not grants)
    # is what separates tenants. Append-only tables later REVOKE UPDATE/DELETE explicitly.
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO rekebo_app, rekebo_admin"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        "GRANT USAGE, SELECT ON SEQUENCES TO rekebo_app, rekebo_admin"
    )


def downgrade() -> None:
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES FROM rekebo_app, rekebo_admin"
    )
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES FROM rekebo_app, rekebo_admin"
    )
