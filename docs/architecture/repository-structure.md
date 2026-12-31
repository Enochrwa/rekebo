# Repository structure

```
rekebo/
├─ backend/                      Python 3.13 · FastAPI · one deployable (API + workers)
│  ├─ pyproject.toml             uv project; ruff, mypy, pytest, import-linter config
│  ├─ app/
│  │  ├─ main.py                 App factory, router registration, middleware
│  │  ├─ core/                   config (pydantic-settings), security, logging, errors (problem+json),
│  │  │                          jobs.py (queue facade), outbox.py, idempotency.py, pagination.py, i18n.py,
│  │  │                          channels.py (NotificationChannel port), clock.py, phone.py, client_ip.py
│  │  ├─ db/                     engine/session, RLS helpers (SET LOCAL), base model, UUIDv7, types
│  │  ├─ modules/<name>/         api · schemas · service · repo · models · events · tests  (see overview §2)
│  │  ├─ integrations/           whatsapp · sms · payments · maps · storage · asr · push · email
│  │  │                          (adapters implementing interfaces owned by modules)
│  │  └─ workers/                outbox dispatcher, scheduled jobs (reminders, hash-chain verify, retention)
│  ├─ migrations/                Alembic (expand/migrate/contract)
│  ├─ openapi/                   Generated openapi.json (committed, diffed in CI)
│  ├─ scripts/                   seed (synthetic data), admin tasks, import (admin areas, categories)
│  └─ tests/                     cross-module/integration, isolation tests, contract tests, fixtures
│
├─ frontend/                     Next.js (App Router) — website, PWA, shop dashboard, admin
│  ├─ src/app/                   app/(app) interactive routes; pages/ light public pages
│  ├─ src/features/<feature>/    Feature code: components, hooks, queries (mirrors mobile features)
│  ├─ src/components/ui/         Design-system components (tokens only)
│  ├─ src/lib/                   api client wiring, auth, tenant resolution, analytics
│  ├─ src/i18n/                  next-intl config, loaders for packages/i18n
│  ├─ src/styles/                Tailwind v4 entry, token import
│  ├─ public/                    Icons, manifest, assetlinks.json (served), robots
│  └─ tests/                     Playwright e2e, a11y checks
│
├─ mobile/                       Expo · React Native — Android first
│  ├─ app/                       Expo Router routes
│  ├─ src/features/<feature>/    Same feature names as web
│  ├─ src/ui/                    Primitives on tokens
│  ├─ src/lib/                   api, auth, offline outbox, push, storage
│  ├─ src/i18n/                  Loader for packages/i18n
│  ├─ assets/                    Icons, splash
│  └─ tests/                     Jest, Maestro flows
│
├─ packages/                     Shared TypeScript (pnpm workspaces)
│  ├─ api-client/                GENERATED from backend/openapi/openapi.json
│  ├─ design-tokens/             Colours, spacing, type, motion → Tailwind theme + RN theme
│  ├─ i18n/                      rw/ en/ fr/ JSON catalogs + key linter
│  ├─ validators/                Rules mirroring the server (Zod schemas under /schemas)
│  └─ config/                    tsconfig / eslint / prettier presets
│
├─ infra/
│  ├─ docker/                    compose.dev.yml, Dockerfiles (backend, frontend), prod compose
│  ├─ caddy/                     Caddyfile (tenant host handling, headers, rate limits)
│  ├─ observability/             Prometheus, Grafana dashboards, Loki, alert rules
│  ├─ terraform/                 OpenTofu: DNS, buckets, GitHub settings
│  ├─ alert-relay/               Alertmanager webhook → WhatsApp to the on-call phone
│  └─ scripts/                   backup/restore, key rotation, smoke tests
│
├─ docs/                         This documentation set
├─ .github/                      CI workflows, templates, CODEOWNERS
└─ (root) README, CONTRIBUTING, SECURITY, pnpm-workspace.yaml, package.json, turbo.json (S0)
```

## Rules that keep the structure stable

1. **Feature names match across web, mobile and backend modules** (`quotes`, `tickets`, `devices` …) so any feature can be found in three places by one word.
2. **A new backend module** = new folder with the seven sub-folders, an entry in `overview.md`, and import-linter contracts. Folders for all planned modules already exist (empty) so Stage 5+ work does not reshape the tree.
3. **No business logic in routers, React components or mobile screens**: logic goes to `service/` (backend) or `features/*/hooks` (clients).
4. **Shared code goes in `packages/` only when used by ≥2 apps**; otherwise it stays local.
5. **Generated code is never edited** (`packages/api-client`, `backend/openapi`). Regenerate.
6. **Integrations never import modules**; modules define the interface (`Protocol`) and the integration implements it, injected at startup.
7. **Country and category specifics are data** (rows, JSON), not folders or branches of code.
8. **Top-level names are frozen**: `backend`, `frontend`, `mobile`, `packages`, `infra`, `docs`.

> **Exception (ADR-0018):** `frontend/src/pages/` exists for exactly one route, the public shop page
> `pages/[slug].tsx`, which uses the Pages Router so it can ship **zero client JavaScript**. Everything
> interactive stays in `src/app/` (App Router). Do not add other Pages Router routes.
