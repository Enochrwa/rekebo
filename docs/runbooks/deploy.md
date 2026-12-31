# Deploy

Rules: migrations are **expand-only** and compatible with the previous app version (expand → migrate → contract). A migration that drops or renames something ships in two releases.

## Staging
The `deploy` workflow runs after `release` publishes a tag, or by hand (Actions → deploy). It connects to the host, checks out the tag and runs `infra/scripts/deploy.sh`. Production is the same job behind the `production` environment's approval. Until H-26 is done it reports that there is nothing to deploy to.

## First time on an app host
1. Env files, mode 600, from `infra/docker/env/`: `prod.env`, `web.env`, `edge.env` in `/etc/rekebo/`. `INTERNAL_API_TOKEN` is the same in `prod.env` and `web.env`.
2. Signing keys, readable by the image's user (uid 10001):
   ```
   mkdir -p /etc/rekebo/secrets
   openssl genpkey -algorithm ed25519 -out /etc/rekebo/secrets/jwt_ed25519.pem
   openssl genpkey -algorithm ed25519 -out /etc/rekebo/secrets/passport_ed25519.pem
   chown 10001 /etc/rekebo/secrets/*.pem && chmod 400 /etc/rekebo/secrets/*.pem
   ```
   Keep a copy in the password manager: a lost Passport key cannot sign new history under the same id.
3. In GitHub, set the repository variables `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_SITE_URL` (the `release` workflow refuses to build a web image without them).

## Production (tag + approval)
1. Pre-flight on the release PR: backend, web and mobile CI green; `restore-drill` workflow green within the last 30 days; no open critical/high security findings.
2. **Backup checkpoint**: `infra/backup/backup.sh` (must print `backup ok`). Note the file name in the release thread.
3. Tag: `git tag vX.Y.Z && git push origin vX.Y.Z`. The `release` workflow publishes both images under that tag.
4. On the app host:
   ```
   SMOKE_URL=https://api.rekebo.com/v1/meta/ready infra/scripts/deploy.sh vX.Y.Z
   ```
   It runs the preflight, pulls, migrates, waits until every service is healthy, and starts the previous release again if the new one is not. The first release has nothing to go back to.
5. **Canary**: sign in with a staff phone; open a public shop page; request a code. Watch the dashboard for 15 minutes: 5xx ratio under 2%, p95 steady.
6. A bad canary → [rollback.md](rollback.md).

## Mobile
JS-only changes go out as an OTA update on the `production` channel; native changes need a store build (`mobile-build` → `mobile-submit`). Raise `MIN_SUPPORTED_MOBILE_VERSION` only after the new build is live in the store and rolled out; the old app then shows the update screen.

## Environment variables that must exist (production refuses to start without them)
JWT signing key, `AUTH_HMAC_KEY_BASE64`, `FIELD_ENCRYPTION_KEK_BASE64`, `BLIND_INDEX_PEPPER_BASE64`, storage and database URLs, `METRICS_TOKEN`, `SENTRY_DSN`. `MFA_ENFORCE_STAFF=false` is rejected at startup.
