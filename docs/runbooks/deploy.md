# Deploy

Rules: migrations are **expand-only** and compatible with the previous app version (expand → migrate → contract). A migration that drops or renames something ships in two releases.

## Staging (automatic on merge to `main`)
CI builds images, scans them (Trivy), pushes to GHCR; `deploy-staging` pulls over SSH, runs migrations, smoke-tests.

## Production (tag + approval)
1. Pre-flight on the release PR: backend, web and mobile CI green; `restore-drill` workflow green within the last 30 days; no open critical/high security findings.
2. **Backup checkpoint**: `infra/backup/backup.sh` (must print `backup ok`). Note the file name in the release thread.
3. Tag: `git tag vX.Y.Z && git push origin vX.Y.Z`; approve `deploy-prod`.
4. The job does, in order (you can do the same by hand):
   ```
   export RELEASE_TAG=vX.Y.Z
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml pull
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml --profile migrate run --rm migrate
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml up -d --remove-orphans
   ```
5. **Canary**: `curl -fsS https://api.rekebo.com/v1/meta/ready`; sign in with a staff phone; open a public shop page; request a code. Watch the dashboard for 15 minutes: 5xx ratio under 2%, p95 steady.
6. Failed health check → the job rolls back by itself; if you are doing it by hand see [rollback.md](rollback.md).

## Mobile
JS-only changes go out as an OTA update on the `production` channel; native changes need a store build (`mobile-build` → `mobile-submit`). Raise `MIN_SUPPORTED_MOBILE_VERSION` only after the new build is live in the store and rolled out; the old app then shows the update screen.

## Environment variables that must exist (production refuses to start without them)
JWT signing key, `AUTH_HMAC_KEY_BASE64`, `FIELD_ENCRYPTION_KEK_BASE64`, `BLIND_INDEX_PEPPER_BASE64`, storage and database URLs, `METRICS_TOKEN`, `SENTRY_DSN`. `MFA_ENFORCE_STAFF=false` is rejected at startup.
