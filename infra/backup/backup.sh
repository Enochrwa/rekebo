#!/usr/bin/env bash
# Nightly logical backup to TWO independent providers (S6-08). Run from cron/systemd on the DB host:
#   BACKUP_DATABASE_URL=postgres://rekebo_backup@... BACKUP_PASSPHRASE_FILE=/etc/rekebo/backup.key \
#   RCLONE_PRIMARY=r2:rekebo-backups RCLONE_SECONDARY=b2:rekebo-backups-eu infra/backup/backup.sh
# The dump is encrypted client-side (age/openssl) BEFORE it leaves the host, so neither provider
# can read it. Retention: 14 daily, 8 weekly, kept per provider by lifecycle rules (see README).
set -euo pipefail
: "${BACKUP_DATABASE_URL:?}" "${BACKUP_PASSPHRASE_FILE:?}" "${RCLONE_PRIMARY:?}" "${RCLONE_SECONDARY:?}"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
file="rekebo-${stamp}.dump.enc"

pg_dump --format=custom --no-owner --no-privileges "$BACKUP_DATABASE_URL" \
  | openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass "file:${BACKUP_PASSPHRASE_FILE}" \
  > "${work}/${file}"
sha256sum "${work}/${file}" | awk '{print $1}' > "${work}/${file}.sha256"

# both copies must succeed: the job fails (and alerts) if either provider refuses
for remote in "$RCLONE_PRIMARY" "$RCLONE_SECONDARY"; do
  rclone copyto "${work}/${file}" "${remote}/daily/${file}" --checksum
  rclone copyto "${work}/${file}.sha256" "${remote}/daily/${file}.sha256"
done
# the Sunday copy is the weekly one
if [ "$(date -u +%u)" = "7" ]; then
  for remote in "$RCLONE_PRIMARY" "$RCLONE_SECONDARY"; do
    rclone copyto "${remote}/daily/${file}" "${remote}/weekly/${file}"
  done
fi
# heartbeat for the BackupMissing alert (node_exporter textfile collector)
textfile="${NODE_EXPORTER_TEXTFILE_DIR:-/var/lib/node_exporter/textfile}"
if [ -d "$textfile" ]; then
  printf '# TYPE rekebo_backup_last_success_timestamp_seconds gauge\nrekebo_backup_last_success_timestamp_seconds %s\n' "$(date +%s)" \
    > "$textfile/rekebo_backup.prom.tmp" && mv "$textfile/rekebo_backup.prom.tmp" "$textfile/rekebo_backup.prom"
fi
echo "backup ok: ${file} -> primary + secondary"
