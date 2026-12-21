#!/usr/bin/env bash
# Migration rehearsal (S11-06): take a copy of production-shaped data, upgrade it to head, prove the
# downgrade path for the newest migration, upgrade again, and compare row counts before/after.
#   REHEARSAL_DATABASE_URL=postgresql+asyncpg://rekebo_migrator:...@host/scratch_copy \
#   REHEARSAL_PSQL_URL=postgresql://rekebo_migrator:...@host/scratch_copy \
#     infra/scripts/migration-rehearsal.sh
set -euo pipefail
: "${REHEARSAL_DATABASE_URL:?}" "${REHEARSAL_PSQL_URL:?}"
cd "$(dirname "$0")/../../backend"
export ALEMBIC_DATABASE_URL="$REHEARSAL_DATABASE_URL"
alembic="${ALEMBIC:-alembic}"
count() { psql "$REHEARSAL_PSQL_URL" -Atc "SELECT string_agg(relname||'='||n_live_tup, ',' ORDER BY relname) FROM pg_stat_user_tables" ; }
exact() {
  for t in $(psql "$REHEARSAL_PSQL_URL" -Atc "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename NOT IN ('alembic_version') ORDER BY 1"); do
    echo "$t=$(psql "$REHEARSAL_PSQL_URL" -Atc "SELECT count(*) FROM \"$t\"")"
  done
}
before="$(exact | grep -v -E '^(mfa_factors|mfa_recovery_codes)=')"
start=$(date +%s)
$alembic upgrade head
up=$(( $(date +%s) - start ))
head_rev="$(psql "$REHEARSAL_PSQL_URL" -Atc 'SELECT version_num FROM alembic_version')"
$alembic downgrade -1
$alembic upgrade head
after="$(exact | grep -v -E '^(mfa_factors|mfa_recovery_codes)=')"
if [ "$before" != "$after" ]; then echo "row counts changed across the rehearsal"; diff <(echo "$before") <(echo "$after"); exit 1; fi
printf '{"drill":"migration","head":"%s","upgrade_seconds":%s,"downgrade_roundtrip":"ok","row_counts":"unchanged","result":"pass"}\n' "$head_rev" "$up"
