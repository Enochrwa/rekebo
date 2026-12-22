#!/usr/bin/env bash
# End-to-end backup → encrypt → copy → verify → restore → sanity drill (S11-04).
# Runs the SAME dump/encrypt/checksum/restore steps as infra/backup/*.sh, but against local
# directories standing in for the two providers, so it can be rehearsed anywhere and in CI.
#   SOURCE_DATABASE_URL=postgresql://... SCRATCH_ADMIN_URL=postgresql://postgres@.../postgres \
#     infra/scripts/restore-drill.sh
# Prints a one-line JSON result you paste into the sprint report / drill log.
set -euo pipefail
: "${SOURCE_DATABASE_URL:?}" "${SCRATCH_ADMIN_URL:?}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
primary="$work/primary"; secondary="$work/secondary"; mkdir -p "$primary/daily" "$secondary/daily"
pass="$work/backup.key"; openssl rand -base64 48 > "$pass"
started=$(date +%s)
file="rekebo-drill.dump.enc"

pg_dump --format=custom --no-owner --no-privileges "$SOURCE_DATABASE_URL" \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass "file:$pass" > "$work/$file"
sha256sum "$work/$file" | awk '{print $1}' > "$work/$file.sha256"
for dir in "$primary" "$secondary"; do cp "$work/$file" "$work/$file.sha256" "$dir/daily/"; done
backup_done=$(date +%s)

# A flipped bit must be caught by the checksum, not by a failed restore at 3 a.m.
cp "$secondary/daily/$file" "$work/tampered"; printf 'x' | dd of="$work/tampered" bs=1 seek=100 conv=notrunc 2>/dev/null
[ "$(sha256sum "$work/tampered" | awk '{print $1}')" != "$(cat "$secondary/daily/$file.sha256")" ] \
  || { echo "tamper not detected"; exit 1; }

[ "$(sha256sum "$secondary/daily/$file" | awk '{print $1}')" = "$(cat "$secondary/daily/$file.sha256")" ] \
  || { echo "checksum mismatch"; exit 1; }
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass "file:$pass" < "$secondary/daily/$file" > "$work/restore.dump"

scratch="rekebo_drill_$$"
psql "$SCRATCH_ADMIN_URL" -qc "CREATE DATABASE $scratch"
trap 'psql "$SCRATCH_ADMIN_URL" -qc "DROP DATABASE IF EXISTS $scratch" >/dev/null; rm -rf "$work"' EXIT
base="${SCRATCH_ADMIN_URL%/*}"
psql "$base/$scratch" -qc "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pg_trgm; CREATE EXTENSION IF NOT EXISTS pgcrypto" >/dev/null 2>&1 || true
pg_restore --no-owner --no-privileges --exit-on-error -d "$base/$scratch" "$work/restore.dump"
restore_done=$(date +%s)

# Row counts must match the source table by table (data present), and the schema version too.
tables=$(psql "$SOURCE_DATABASE_URL" -Atc "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")
mismatch=0; n=0
for t in $tables; do
  a=$(psql "$SOURCE_DATABASE_URL" -Atc "SELECT count(*) FROM \"$t\"")
  b=$(psql "$base/$scratch" -Atc "SELECT count(*) FROM \"$t\"")
  n=$((n+1)); [ "$a" = "$b" ] || { echo "row-count mismatch in $t: $a vs $b"; mismatch=1; }
done
va=$(psql "$SOURCE_DATABASE_URL" -Atc "SELECT version_num FROM alembic_version")
vb=$(psql "$base/$scratch" -Atc "SELECT version_num FROM alembic_version")
[ "$va" = "$vb" ] || { echo "schema version differs: $va vs $vb"; mismatch=1; }
[ $mismatch = 0 ] || exit 1
printf '{"drill":"restore","tables_compared":%s,"schema_version":"%s","backup_seconds":%s,"restore_seconds":%s,"dump_bytes":%s,"tamper_detected":true,"result":"pass"}\n' \
  "$n" "$va" "$((backup_done-started))" "$((restore_done-backup_done))" "$(stat -c %s "$work/$file")"
