# Onboard a new VPS (Rwanda provider)

Data stays in Rwanda (ADR-0008): app, data and backup hosts are with Rwanda providers; observability may sit on a small separate VM there too.

1. Provision Ubuntu LTS, private network between hosts, public IP only on the app host (80/443). SSH by key, root login off, `ufw` default deny.
2. Docker + compose plugin, `unattended-upgrades`, `node_exporter` (textfile directory `/var/lib/node_exporter/textfile` for the backup heartbeat).
3. Create `/etc/rekebo/{prod,web,edge}.env` (mode 600, owned by root) from the password manager. Production refuses to start with missing or default secrets.
4. **Data host**: PostgreSQL 17 + PostGIS, roles `rekebo_migrator`, `rekebo_app` (no superuser, no BYPASSRLS), listen on the private address only, WAL archiving to the second provider, cron for `infra/backup/backup.sh`.
5. **App host**: clone the repo at the release tag into `/opt/rekebo`, run the migration then `up -d` ([deploy.md](deploy.md)).
6. DNS: `api`, apex and wildcard to the app host; Caddy obtains certificates (DNS-01 for the wildcard).
7. Add the host to Prometheus targets, confirm node metrics and the backup heartbeat appear, run the restore drill against the new data host before it takes real traffic.
