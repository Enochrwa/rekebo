#!/usr/bin/env bash
# Monthly restore drill: pull the newest backup from the SECONDARY provider, decrypt, restore into
# a scratch database and run sanity queries. A backup that was never restored is a hope, not a backup.
set -euo pipefail
: "${BACKUP_PASSPHRASE_FILE:?}" "${RCLONE_SECONDARY:?}" "${SCRATCH_DATABASE_URL:?}"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
latest="$(rclone lsf "${RCLONE_SECONDARY}/daily" --include '*.dump.enc' | sort | tail -1)"
rclone copyto "${RCLONE_SECONDARY}/daily/${latest}" "${work}/${latest}"
rclone copyto "${RCLONE_SECONDARY}/daily/${latest}.sha256" "${work}/${latest}.sha256"
[ "$(sha256sum "${work}/${latest}" | awk '{print $1}')" = "$(cat "${work}/${latest}.sha256")" ] \
  || { echo "checksum mismatch"; exit 1; }
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass "file:${BACKUP_PASSPHRASE_FILE}" \
  < "${work}/${latest}" > "${work}/restore.dump"
pg_restore --no-owner --no-privileges --clean --if-exists -d "$SCRATCH_DATABASE_URL" "${work}/restore.dump"
psql "$SCRATCH_DATABASE_URL" -v ON_ERROR_STOP=1 -c \
  "SELECT (SELECT count(*) FROM businesses) AS shops, (SELECT count(*) FROM tickets) AS tickets, \
          (SELECT count(*) FROM quote_snapshots) AS snapshots, (SELECT max(created_at) FROM ticket_events) AS newest_event;"
echo "restore drill ok: ${latest}"
