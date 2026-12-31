# Technology stack and rationale

Versions are "current stable at Sprint 0, then pinned by lockfile". Check each in Sprint 0 task S0-02 and record the pinned versions in `docs/adr/0001-*.md`. Items marked **verify** were not confirmed by research and must be checked before commitment.

## 1. Decision table

| Layer | Choice | Why | Rejected / deferred |
|---|---|---|---|
| Backend language | **Python 3.13** | Your strongest backend skill; fast to iterate; rich geo/data/ML ecosystem for Stage 4+ Intelligence | Go/Rust (slower for one person; no gain at this scale); Node backend (would fragment the data/ML path) |
| API framework | **FastAPI** + Pydantic v2 | OpenAPI generated from types → typed web and mobile clients; async | Django (heavier, admin not needed); Flask |
| ORM / migrations | **SQLAlchemy 2.x (async) + Alembic**, asyncpg | Mature, explicit, works with RLS and PostGIS (GeoAlchemy2) | SQLModel (thin wrapper, less control) |
| Package manager | **uv**; tooling **ruff**, **mypy (strict)**, **pytest**, **import-linter** | Fast, reproducible | Poetry, pip-tools |
| Database | **PostgreSQL 17 + PostGIS** (18 acceptable if extension/backup tooling supports it — decide S0) | Relational integrity, RLS, geospatial, FTS, JSONB; one engine for most needs | MongoDB (the doc's MERN suggestion — poor fit for ledger, RLS and geo joins) |
| Extensions | `postgis`, `pg_trgm`, `unaccent`, `btree_gist`, `pgcrypto` (UUID/crypto helpers) | Kinyarwanda has no stemmer → trigram + synonym table first | Meilisearch/Typesense deferred to Stage 5 behind `SearchBackend` |
| IDs | **UUIDv7** (time-ordered) + separate unguessable `public_code` (12-char Crockford base32) for QR/URLs | Index-friendly, non-enumerable public ids | Auto-increment ints; UUIDv4 |
| Cache / rate limit | **Redis 7** (or Valkey) | Rate limits and the job queue (OTP throttles live in Postgres, ADR-0017) | Memcached |
| Background jobs | **Dramatiq + Redis** behind `core/jobs.py` + **transactional outbox in Postgres** | Simple, reliable, sync/async friendly; outbox makes broker choice swappable | Celery (heavier), ARQ (maintenance mode), Kafka (overkill) |
| Web framework | **Next.js (App Router) + React 19 + TypeScript (strict)** | SSR/ISR gives indexable, light Duka pages; one app for public pages, customer app, shop dashboard, admin | Vite SPA (poor SEO for `rekebo.com/{slug}`); Remix |
| Web UI | **Tailwind CSS v4 + shadcn/ui (Radix)**, `next-intl`, TanStack Query, React Hook Form + Zod, **Serwist** (PWA/service worker) | Accessible primitives, tiny runtime | Material UI (heavy) |
| Mobile | **Expo (latest stable SDK; New Architecture only) + React Native + Expo Router**, TanStack Query, `expo-sqlite` for offline outbox, `expo-secure-store`, `expo-notifications` | Matches your HandyRwanda experience; OTA updates; EAS Build free tier or local builds | Flutter (new language, no shared TS code); bare RN (no benefit) |
| Mobile styling | Own primitives on `StyleSheet` fed by `packages/design-tokens` | Zero dependency churn on a styling library; tokens shared with web | NativeWind, Tamagui (churn risk) |
| Maps | **MapLibre** (GL JS on web, `@maplibre/maplibre-react-native` on mobile) + OpenStreetMap data; **Protomaps PMTiles** single-file basemap on object storage | No per-load map fees; list view stays default | Google Maps (cost, key abuse, data leaves Rwanda) |
| Geocoding | Seeded **Rwanda admin hierarchy** (province → district → sector → cell → village) + shop pin picker; Nominatim/Photon self-hosted only if needed | Discovery works with district fallback and no external calls | Google Geocoding |
| Auth | **Own implementation**: phone OTP → short-lived JWT access + rotating refresh (httpOnly cookie on web, SecureStore on mobile); Argon2id for any passwords (admins) | Phone-first, residency-safe, no vendor lock | Auth0/Clerk/Firebase Auth (data abroad, SMS pricing, lock-in) |
| Messaging | **WhatsApp Business Cloud API** + **SMS aggregator** behind one `NotificationChannel` interface; Expo/FCM for push | WhatsApp is the real channel; SMS is the fallback | Building directly on one vendor |
| SMS aggregator | Africa's Talking, Intouch SMS, or equivalent — **verify** Rwanda sender-ID rules, pricing, delivery | Pick in S1 spike | — |
| Payments | **Licensed PSP/aggregator** (Flutterwave and IremboPay are BNR-licensed per their own sites; IntouchPay, Paypack also exist) behind `PaymentProvider`; direct MTN MoMo / Airtel API later for volume | Faster, compliant; Rekebo never holds funds | Direct MoMo first (two integrations, two KYC processes) |
| Ledger | **Double-entry ledger in Postgres from day one** (even before payments) | Impossible to retrofit cleanly | Single "payments" table |
| ASR (Sauti) | Evaluate Kinyarwanda ASR (Common Voice / Digital Umuganda models, hosted providers) in a spike; behind `AsrProvider` | Quality must be tested on noisy audio | Committing early |
| Reverse proxy / TLS | **Caddy** (automatic TLS; wildcard via DNS-challenge plugin) | Simplest wildcard TLS for `*.rekebo.com` | Nginx + certbot, Traefik |
| Containers / deploy | **Docker + Compose** on Rwanda VPS; GHCR registry; deploy via GitHub Actions + SSH | Right-sized | Kubernetes (deferred), serverless (data residency, cold starts) |
| IaC | **OpenTofu** (DNS, buckets, GitHub); servers set up by the runbooks | Open-source, reproducible | Click-ops |
| CI/CD | **GitHub Actions** | Free for your usage; secret scanning alongside | — |
| Observability | **OpenTelemetry** → self-hosted **Grafana + Prometheus + Loki** (+ Tempo later); **GlitchTip** (Sentry-compatible) self-hosted for errors | Telemetry stays in Rwanda | Sentry SaaS/Datadog (data abroad) |
| Feature flags | DB-backed flags + `GET /v1/meta/client-config` | No vendor; supports forced upgrade | LaunchDarkly |
| Secrets | **SOPS + age** in repo for infra config; runtime secrets from env/host secret store; later OpenBao/Vault | Cheap, auditable | Plain `.env` in prod |
| Testing | pytest, Hypothesis, Testcontainers, **Schemathesis** (contract fuzz), Vitest + Testing Library, **Playwright** (web e2e), **Maestro** (mobile e2e), k6 (load) | Covers pyramid | — |
| Monorepo (JS) | **pnpm workspaces + Turborepo** | Shared packages, cached builds | Nx (heavier) |
| Docs | Markdown in repo + ADRs | Versioned with code | Wiki |

## 2. Why a monorepo with `backend/`, `frontend/`, `mobile/` plus `packages/`

The three top-level app folders you asked for stay exactly as requested. `packages/` holds the glue that prevents duplication and later rework: the **generated API client** (from FastAPI's OpenAPI), **design tokens** (colours, spacing, type scale from the brand brief), **i18n catalogs** (one set of `rw/en/fr` strings used by web and mobile), **Zod validators** derived from the same constraints, and shared **TS/ESLint config**. See ADR-0001 and `repository-structure.md`.

## 3. Language, currency and locale conventions (never change later)

- Locales: `rw` (Kinyarwanda, default), `en`, `fr`; `sw` reserved. ICU MessageFormat; **no string concatenation**; backend returns error codes, clients translate.
- Currency: RWF integer amounts (BIGINT whole units) with ISO 4217 code column; display via `Intl.NumberFormat`.
- Time: `timestamptz` UTC in DB/API (ISO 8601); display in `Africa/Kigali` (per-country timezone config for expansion).
- Phone: E.164 normalised (`+2507…`), validated with `phonenumbers`/`libphonenumber-js`.

## 4. Free and low-cost infrastructure — an honest picture

There is **no large, free, forever, Rwanda-resident storage**. The plan separates data by class so free tiers are used only where legally and technically safe, and upgrades are configuration changes.

| Need | Free/cheap option | Limits (verified where noted) | Safe for |
|---|---|---|---|
| Public images, PMTiles basemap, static assets | **Cloudflare R2** | Free: 10 GB-month storage, 1 M Class A and 10 M Class B ops per month, **zero egress** (Cloudflare pricing page, updated 2026-10) | C0 only |
| CDN for public pages | Cloudflare (free plan) | Fine for personal-data-free pages | C0 only |
| Source, CI, container registry | GitHub (free tier / GHCR) | Minutes and storage quotas apply — **verify** private-repo minutes | Code only |
| Prototype hosting with synthetic data | Any free tier (Fly.io, Render, Neon, Supabase, Oracle Always Free — **verify** current terms) | Changes often; cold starts | Synthetic data only |
| Mobile builds / OTA | Expo EAS free plan or local builds (`npx expo run:android`) | Build quotas on free plan | Code only |
| Production compute/DB/private storage | Rwanda providers: **TrAC My.cloud** (Tier III, locally hosted cloud), **PAIX Kigali**, **Africa Data Centres KGL1**, MTN/Liquid facilities — obtain quotes in S0 | No hyperscaler on-ramp in Kigali as of Sept 2025 (Inflect) — expect Rwanda VPS pricing, not AWS-style credits | C2/C3 |

**Image budget maths.** Target ≤150 KB per stored image (client-side compression to ~1280 px WebP/AVIF + server variants). 10 GB ≈ 65,000 public images. Business doc Year 1 (150 shops × ~30 photos) ≈ 4,500 images ≈ 0.7 GB — free tier is enough through Year 2; evidence photos (C3) live in private Rwanda storage and are sized separately (~1–2 GB/month at 500 jobs/month).

**Private object storage** in Rwanda: run an S3-compatible service on the Rwanda VPS (candidates: **Garage**, **SeaweedFS**; MinIO's community edition has reportedly moved toward maintenance-only — **verify** before choosing) or a provider's S3 offering if TrAC/ADC has one. All code talks to an `ObjectStorage` interface using the S3 API (aioboto3), so the choice is reversible.

## 5. Storage strategy

```
Upload → media module → virus/size/type check → strip EXIF (GPS) → resize variants (worker)
        ├─ classification = public  → R2 public bucket  (shop logo, cover, catalog photos)
        └─ classification = private → Rwanda private bucket, served via short-lived signed URLs
```

`media_assets` rows record `classification`, `bucket`, `key`, `sha256`, `owner_ref`, `variants`; moving a bucket is a data copy plus one config change, not a code change.

## 6. Dependency policy

Pin everything; Dependabot weekly; `pip-audit`, `pnpm audit`, Trivy (images) in CI; no dependency added without checking licence, maintenance and size (web bundle budget: ≤100 KB gzipped JS on public pages).

## Python version (re-validated 2026-12-03, ADR-0018)
Backend runs on **Python 3.13**. Checked on PyPI that numpy, scipy, pandas, scikit-learn, PyTorch,
TensorFlow, JAX, ONNX Runtime, XGBoost, LightGBM and transformers all publish Python 3.12–3.14 support,
so 3.13 is not a blocker for any ML library on the roadmap (ML starts in Stage 4, ADR-0001). We stay on
3.13 rather than 3.14: 3.14's ecosystem wheels are younger, and 3.12 is already the floor several of
these libraries will drop first. Revisit when a library we actually adopt requires 3.14 or when 3.13
nears end of security support; ML dependencies go into an optional `ml` dependency group, not the API image.
