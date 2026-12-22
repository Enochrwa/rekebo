# Restore from backup

**Targets**: RPO ≤ 15 min with WAL archiving (nightly dump is the floor), RTO ≤ 4 h. Backups are encrypted on the host before upload to two providers; the passphrase is in the password manager and as a sealed offline copy.

## Monthly drill (and before every pilot wave / launch)
Automated: the `restore-drill` workflow runs `infra/scripts/restore-drill.sh` (dump → encrypt → checksum → tamper check → decrypt → restore → compare every table's row count and the schema version) and `infra/scripts/migration-rehearsal.sh`. By hand on the isolated VM, from the **secondary** provider:
```
BACKUP_PASSPHRASE_FILE=/etc/rekebo/backup.key RCLONE_SECONDARY=b2:rekebo-backups-eu \
SCRATCH_DATABASE_URL=postgresql://... infra/backup/restore-check.sh
```
Paste the result in [drill-log.md](drill-log.md) with the time it took.

## Real restore
1. Declare SEV1. Stop writes: `docker compose ... stop api worker actors` (the web shows its maintenance page when the API is down).
2. Pick the newest good file: `rclone lsf $RCLONE_SECONDARY/daily | sort | tail`. Verify checksum, decrypt, `pg_restore` into a **new** database on the data host.
3. Run the sanity SQL from `restore-check.sh` and open a few shops, tickets and a Passport page through a staging API pointed at the restored DB.
4. Replay WAL to the target time if archiving is on (point-in-time recovery).
5. Switch `DATABASE_URL` to the restored database, `up -d`, run the canary from [deploy.md](deploy.md).
6. Media: restore from bucket versioning (`rclone` from the secondary).
7. Anything written between the backup and the incident is lost: list it for the post-mortem, and tell affected shops through the support channel.
8. If the cause was an attack, treat as a breach: [breach-response.md](breach-response.md).
