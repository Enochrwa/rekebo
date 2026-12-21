# Incident triage

## Severity

| Level | Meaning | Response |
|---|---|---|
| SEV1 | Nobody can sign in or request; data exposed or lost | Page now. Everything else stops. Breach? Go to [breach-response.md](breach-response.md) |
| SEV2 | A core flow is degraded (quotes, messages, uploads) for many | Within 30 min, same day fix or rollback |
| SEV3 | One feature or one shop; workaround exists | Next working day, ticket |

## First five minutes

1. **Is it us?** `curl -fsS https://api.rekebo.com/v1/meta/ready` — 200 means the API and database answer.
2. **What changed?** The last deploy (GitHub Actions `deploy-prod`) or a flag flip. A release in the last hour → [rollback.md](rollback.md).
3. **Look at the dashboard** "Rekebo — API and queues": 5xx ratio, p95, outbox backlog and oldest waiting item, messages sent vs failed.
4. **Logs**: `docker compose -f infra/docker/compose.prod.yml logs --since 15m api worker | grep -E '"status": 5|error'`. Logs carry `request_id`; the same id is in the `X-Request-Id` header a user can read out and in GlitchTip.
5. **Contain with a flag before you debug**: `SHOP_MODE_ENABLED=false`, `PUSH_ENABLED=false` in `/etc/rekebo/prod.env`, then `docker compose ... up -d api`. Clients read these through `/v1/meta/client-config` and hide the feature.

## Alert → first move

| Alert | First move |
|---|---|
| ApiHighErrorRate / ApiDown | Readiness check, last deploy, DB reachable from the app host (`pg_isready -h $DATA_HOST`) |
| OutboxLagging | `worker` container running? `docker compose logs worker`. Restart it. Messages are safe in the table |
| DeadLettersGrowing | `SELECT topic, last_error FROM dead_letters ORDER BY id DESC LIMIT 20;` fix cause, then replay |
| MessagesFailing / OtpSpendAboveBudget | [otp-provider-outage.md](otp-provider-outage.md) |
| BackupMissing | Run `infra/backup/backup.sh` by hand, read the error; see [restore-from-backup.md](restore-from-backup.md) |
| DiskAlmostFull | `docker system df`, rotate `/var/log/caddy`, check `/var/lib/postgresql` growth |
| CertificateExpiringSoon | Caddy renews itself; check DNS challenge credentials and `docker compose logs caddy` |

## Afterwards

Post-mortem within 5 working days: timeline, cause, what detected it, action items in the backlog with owners. Blameless.
