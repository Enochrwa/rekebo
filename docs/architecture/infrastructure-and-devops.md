# Infrastructure and DevOps

## 1. Environments

| Env | Hosts | Data | Deploy trigger |
|---|---|---|---|
| local | Docker Compose (`infra/docker/compose.dev.yml`) | synthetic seed (`backend/scripts/seed`) | manual |
| staging | 1 Rwanda VPS (API, workers, web, Postgres) | synthetic | merge to `main` |
| production | Rwanda VPS ×2 (app, data) → grow as needed | real | git tag `v*` after manual approval |
| prototype/preview | free tiers | synthetic only | PR (frontend preview only) |

## 2. Production topology (pilot)

```
Cloudflare DNS (+CDN for public, personal-data-free pages only)
   │
Caddy (Rwanda VPS A)  ── TLS, wildcard *.rekebo.com, rate limit
   ├─ web      (Next.js standalone container, 2 replicas later)
   ├─ api      (FastAPI/uvicorn+gunicorn container)
   ├─ worker   (Dramatiq + outbox dispatcher)
   └─ redis
VPS B (data): PostgreSQL+PostGIS primary, WAL archiving; object storage (private bucket)
Backups → second Rwanda provider (encrypted); monthly restore drill
Observability stack: Prometheus, Grafana, Loki, GlitchTip on a small separate VM
```

Scaling path: vertical → add API replicas → read replica for search/analytics → separate worker host → managed Postgres at a Rwanda provider if offered. Kubernetes only when ≥3 independently deployed services exist.

## 3. CI/CD (GitHub Actions)

| Workflow | Trigger | Steps |
|---|---|---|
| `secrets-scan` (exists) | push/PR | gitleaks |
| `backend-ci` | PR touching `backend/**` | uv sync, ruff, mypy, import-linter, pytest (Testcontainers Postgres+PostGIS), OpenAPI generate + oasdiff, pip-audit, Bandit/Semgrep |
| `web-ci` | PR touching `frontend/**`, `packages/**` | pnpm install, typecheck, eslint, vitest, build, bundle-size check, Playwright smoke |
| `mobile-ci` | PR touching `mobile/**`, `packages/**` | typecheck, eslint, jest, `expo-doctor`, EAS/local dev-build on tags |
| `codeql` | weekly + PR | JS/TS, Python |
| `images` | merge to main | build, Trivy scan, push to GHCR with SBOM |
| `deploy-staging` | merge to main | pull images over SSH, `docker compose up -d`, run migrations (expand-only), smoke tests |
| `deploy-prod` | tag + approval | same, plus DB backup checkpoint before migration, canary check, auto-rollback on failed health check |
| `release` | tags | release-please changelog; mobile OTA publish for JS-only changes |

Rules: required status checks on `main`; squash merge; migrations must be backwards compatible with the previous app version (expand → migrate → contract).

## 4. Backups and recovery

- Postgres: continuous WAL archiving + nightly base backup (pgBackRest or WAL-G) to second Rwanda provider; RPO ≤ 15 min; retention 35 days + monthly for 12 months.
- Object storage private bucket: nightly sync to second site; versioning on.
- Keys: backup KEK/age keys in two physically separate secured places (not on the same host).
- **Restore drill monthly** into an isolated VM; time recorded against RTO ≤ 4 h.

## 5. Observability

- Logs: JSON → Loki, 30-day retention, PII scrubber tested in CI.
- Metrics: RED per module (rate, errors, duration), queue depth/lag, DB (connections, replication, bloat), notification delivery rate per channel, OTP cost per day.
- Traces: OpenTelemetry (API→DB→queue) to Tempo later; trace ids always in logs.
- Alerts (to WhatsApp/SMS via the team's own channel): API 5xx > 2% for 5 min, p95 latency, queue lag > 5 min, OTP spend > budget, disk > 80%, backup failure, certificate expiry < 14 days.
- Product analytics: server-side events with pseudonymous ids only; no third-party SDKs on web/mobile at launch.

## 6. Cost envelope (illustrative; replace with real quotes in S0)

| Item | Pilot (monthly) | Notes |
|---|---|---|
| Rwanda VPS ×2 + backup storage | quote needed | Compare TrAC My.cloud, PAIX, ADC, MTN/Liquid |
| Cloudflare (DNS, free CDN, R2 ≤10 GB) | $0 | Public data only |
| Domains (`rekebo.com/.rw/.africa/.co`) | few $/year each | Register same day as clearance |
| WhatsApp conversations/messages | usage-based — **verify** Meta pricing | Throttle and template discipline |
| SMS | per-segment — **verify** | OTP caps and WhatsApp-first |
| Apple Developer / Google Play | $99/yr (Apple) and one-time $25 (Google) — **verify** | iOS can wait; Android first |
| Everything else | $0 | GitHub, Expo free plan/local builds, self-hosted observability |

## 7. Runbooks to write (Sprint 11 gate)

Deploy and rollback · restore from backup · rotate JWT keys / KEK / PSP keys · revoke all sessions · OTP provider outage (switch channel) · WhatsApp template rejected · data-subject request handling · breach response · onboarding a new VPS.
