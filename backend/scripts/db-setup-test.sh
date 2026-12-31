#!/usr/bin/env bash
# Creates roles + a rekebo_test database with extensions. Needs a superuser connection via PG* env vars.
# Used by CI and by developers running tests against a local Postgres.
set -euo pipefail
psql -v ON_ERROR_STOP=1 -d postgres <<'SQL'
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='rekebo_migrator') THEN
    CREATE ROLE rekebo_migrator LOGIN PASSWORD 'rekebo_dev_only' CREATEROLE; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='rekebo_app') THEN
    CREATE ROLE rekebo_app LOGIN PASSWORD 'rekebo_dev_only' NOBYPASSRLS; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='rekebo_admin') THEN
    CREATE ROLE rekebo_admin LOGIN PASSWORD 'rekebo_dev_only' BYPASSRLS; END IF;
END $$;
-- Parallel test runs (pytest -n) copy rekebo_test once per worker.
ALTER ROLE rekebo_migrator CREATEDB;
SELECT 'CREATE DATABASE rekebo_test OWNER rekebo_migrator'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname='rekebo_test')\gexec
SQL
psql -v ON_ERROR_STOP=1 -d rekebo_test -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS unaccent; CREATE EXTENSION IF NOT EXISTS btree_gist; CREATE EXTENSION IF NOT EXISTS pgcrypto;"
echo "test database ready"
