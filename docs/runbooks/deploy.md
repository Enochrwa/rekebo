# Deploy

Rules: migrations are **expand-only** and compatible with the previous app version (expand → migrate → contract). A migration that drops or renames something ships in two releases.

## Staging
CI builds and tests on every merge to `main`. **Deployment itself is manual for now** (there is no deploy workflow yet: see H-26 in [human-tasks.md](../delivery/human-tasks.md)): build and push the images to GHCR, then run the commands in step 4 on the staging app host.

## Production (tag + approval)
1. Pre-flight on the release PR: backend, web and mobile CI green; `restore-drill` workflow green within the last 30 days; no open critical/high security findings.
2. **Backup checkpoint**: `infra/backup/backup.sh` (must print `backup ok`). Note the file name in the release thread.
3. Tag: `git tag vX.Y.Z && git push origin vX.Y.Z`; build and push the images for that tag.
4. On the app host, in order:
   ```
   export RELEASE_TAG=vX.Y.Z
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml pull
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml --profile migrate run --rm migrate
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml up -d --remove-orphans
   ```
5. **Canary**: `curl -fsS https://api.rekebo.com/v1/meta/ready`; sign in with a staff phone; open a public shop page; request a code. Watch the dashboard for 15 minutes: 5xx ratio under 2%, p95 steady.
6. Failed health check or a bad canary → [rollback.md](rollback.md).

## Mobile
JS-only changes go out as an OTA update on the `production` channel; native changes need a store build (`mobile-build` → `mobile-submit`). Raise `MIN_SUPPORTED_MOBILE_VERSION` only after the new build is live in the store and rolled out; the old app then shows the update screen.

## Environment variables that must exist (production refuses to start without them)
JWT signing key, `AUTH_HMAC_KEY_BASE64`, `FIELD_ENCRYPTION_KEK_BASE64`, `BLIND_INDEX_PEPPER_BASE64`, storage and database URLs, `METRICS_TOKEN`, `SENTRY_DSN`. `MFA_ENFORCE_STAFF=false` is rejected at startup.
