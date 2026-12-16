# Backups to a second provider (S6-08)

| What | Where | How often | Kept |
|---|---|---|---|
| Logical dump (`pg_dump -Fc`), encrypted on the host | primary object store **and** a second, unrelated provider | nightly 02:00 Africa/Kigali | 14 daily + 8 weekly per provider |
| Uploaded media (originals + variants) | bucket versioning + `rclone sync` to the second provider | nightly, after the dump | 30 days of deletions |
| Restore drill | scratch DB from the **secondary** copy | monthly, and before every pilot wave | log the result in the sprint report |

Rules that keep it honest:

1. **Two providers, two accounts, two credentials.** A compromised primary key must not be able to
   delete the secondary copy (give the secondary key write-only + list, no delete; let lifecycle
   rules expire old objects).
2. **Encrypt before upload.** The passphrase file lives on the DB host and in the team password
   manager, never in the bucket. Losing it means losing the backup: store a sealed copy offline.
3. **Both uploads must succeed** or the job fails and pages whoever is on call (`backup.sh` exits
   non-zero; wire it to the uptime monitor's heartbeat URL).
4. **A backup is real only after a restore.** Run `restore-check.sh` monthly; it verifies the
   checksum, restores to a scratch DB and prints row counts for the tables a pilot depends on
   (shops, tickets, quote snapshots, newest ticket event).
5. Evidence photos are customer-adjacent data (C2). The media sync uses the same two providers and
   the same "no delete from the primary key" rule; keep the private bucket private on both sides.

Cron example (`/etc/cron.d/rekebo-backup`):

```
0 0 * * * rekebo /opt/rekebo/infra/backup/backup.sh && curl -fsS "$HEARTBEAT_URL" >/dev/null
```

(02:00 Kigali = 00:00 UTC.)
