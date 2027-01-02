# Rekebo

**Fix it. Prove it. Renew it.** — the Repair, Reuse and Device-Life Network for Rwanda (and, in time, Africa).

Rekebo gives every repair shop, technician, parts seller and second-hand dealer a professional digital identity (**Duka**), and every device owner a permanent, honest record of what they own (**Passport**), with a trust layer (verification, evidence, Truth Labels, disputes) underneath.

> Status: **through Sprint 31** (Sprint 35 in progress), with repository separation (S27-01 to S27-03) left to the owner; see [`docs/delivery/sprint-27-28-report.md`](docs/delivery/sprint-27-28-report.md) and [`docs/delivery/human-tasks.md`](docs/delivery/human-tasks.md). Business source of truth: *Rekebo Business Description and Demonstration v1.0 (Dec 2026)*. Engineering source of truth: this repo's `docs/`.

## Repository layout

| Path | What lives here | Stack |
|---|---|---|
| `backend/` | Core API, workers, WhatsApp/SMS bots, integrations | Python, FastAPI, PostgreSQL + PostGIS |
| `frontend/` | Website: public Duka pages (SEO), customer web app, shop dashboard, admin console (PWA) | Next.js, React, TypeScript |
| `mobile/` | Android-first native app for customers and shops | Expo, React Native, TypeScript |
| `packages/` | Code shared by web and mobile: API client (generated), design tokens, i18n strings, validators, lint/TS config | TypeScript |
| `infra/` | Docker, reverse proxy, observability, IaC, ops scripts | Docker, Caddy, OpenTofu, shell |
| `docs/` | Product, architecture, ADRs, sprint plan, delivery rules | Markdown |

## Start here

1. [`docs/README.md`](docs/README.md) — index of every document.
2. [`docs/00-document-review.md`](docs/00-document-review.md) — what the business document leaves open or contradicts, and how this plan resolves it.
3. [`docs/architecture/tech-stack.md`](docs/architecture/tech-stack.md) — technology choices and why.
4. [`docs/delivery/sprint-plan.md`](docs/delivery/sprint-plan.md) — calendar and sprint-by-sprint backlog.
5. [`docs/adr/`](docs/adr/) — architecture decision records (the "one-way doors").

## Principles that shape the code

1. **Truth over theatre** — every health score, price or rating carries a Truth Label (Measured / Inspected / Reported / Manufacturer / Estimated).
2. **Consent is a feature** — personal data moves only with purpose-specific, revocable consent.
3. **Local first** — Kinyarwanda, English, French; WhatsApp and SMS as first-class channels; light pages; works offline.
4. **Rwanda data residency** by default (Law No. 058/2021).
5. **One workflow, many categories** — Discover → Request → Quote → Agree → Deliver → Verify → Review → Pay is category-neutral; categories are data, not code.

## Docker

```bash
docker compose up --build --watch        # web :3000, API :8000/docs, mail :8025, sign-in code 123456
docker compose exec api pytest -q        # backend tests inside the stack
LAN_IP=192.168.x.x API_BIND=0.0.0.0 docker compose --profile mobile up --build --watch   # adds Metro :8081
```

The API port is bound to this machine only unless `API_BIND` says otherwise: the development stack uses a fixed sign-in code.

## Separate repositories

```bash
node tools/export-repo.mjs backend  ../rekebo-backend
node tools/export-repo.mjs frontend ../rekebo-web
node tools/export-repo.mjs mobile   ../rekebo-mobile
```

Run `git init` in each. Each gets its own workflows, Docker files and settings (web and mobile also get the shared `packages/`). After the split, shared code and `contract/openapi.json` no longer sync by themselves (S27).

## Quick start

```bash
cp backend/.env.example backend/.env
docker compose -f infra/docker/compose.dev.yml up -d   # Postgres+PostGIS, Redis, Mailpit
cd backend && uv sync && uv run alembic upgrade head && uv run fastapi dev app/main.py   # API on :8000
pnpm install && pnpm --filter frontend dev                                              # web on :3000
pnpm --filter mobile start                                                              # Expo
```

## End-to-end

`pnpm --filter frontend e2e` runs the Honest Quote journey (guest request → three shops quote → compare → approve) in a browser against the real API and a production web build. It needs PostgreSQL + PostGIS with the test roles (`infra/scripts/db-setup-test.sh`, connecting with the `PG*` variables), ports 3000 and 8000 free, and once: `pnpm --filter frontend exec playwright install chromium`.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md) and [`SECURITY.md`](SECURITY.md). Never commit secrets; a secret scan runs on every push.
