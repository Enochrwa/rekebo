# ADR-0001: Monorepo with backend, frontend, mobile and shared packages

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Web and mobile share API contract, tokens, strings and validators. Backend is Python; the rest is TypeScript. Founder is solo; split repos would multiply overhead.

## Decision
One repository. Top-level folders: backend, frontend, mobile, packages, infra, docs. JS workspaces via pnpm + Turborepo; Python via uv inside backend/. Expo-in-monorepo specifics (Metro config, hoisting) verified in S0-03.

## Consequences
+ One PR can change contract and both clients. + Shared packages prevent drift. − Mixed toolchains need path-filtered CI. Splitting later is possible because boundaries are folders with their own manifests.

## Addendum (Sprint 0, 2026-12-02): pinned versions and deviations from the plan

Verified against the npm registry and a working toolchain on 2026-12-02. Lockfiles (`backend/uv.lock`, `pnpm-lock.yaml`) are authoritative; this table records the intent.

| Component | Pinned | Notes |
|---|---|---|
| Python | 3.13 (`requires-python >=3.13,<3.14`) | Installed via uv |
| FastAPI / SQLAlchemy / Alembic | ≥0.115 / ≥2.0.35 / ≥1.13 (locked) | Async stack with asyncpg |
| PostgreSQL | **17** in compose/CI/prod; **16** used for local verification in the Sprint 0 sandbox | PostGIS 3.5 image `postgis/postgis:17-3.5` — tag must be confirmed on first `docker compose up` (no Docker in the sandbox) |
| Node | **22 LTS** (`engines >=22`) | Plan said 24; 22 is what CI/sandbox use and nothing needs 24 |
| pnpm / Turborepo | 10.34.9 / 2.11.13 | |
| TypeScript | **5.9.3** (not 7.x) | TS 7 exists but typescript-eslint, Next and Expo tooling are validated on 5.x; revisit at the S12 upgrade slot |
| Next.js / React (web) | 16.4.6 / 19.3.1 | |
| next-intl / Tailwind | 4.16.2 / 4.3.5 | |
| Expo SDK / React Native / React (mobile) | **58.1.0 / 0.88.1 / 19.3.0** | Versions of Expo-managed packages copied from `expo/bundledNativeModules.json` (never hand-picked) |
| ESLint / typescript-eslint | 10.16.0 / 8.74.0 | Flat config in `@rekebo/config` |
| Vitest / Jest | 5.1.2 (web) / 30.5.2 + jest-expo 58 (mobile) | |
| zod / openapi-fetch / openapi-typescript | 4.6.7 / 0.17.0 / 7.13.0 | |

Deviations:
1. **Testcontainers replaced by CI service containers + `TEST_DATABASE_URL`** for backend tests (no Docker needed locally if Postgres is installed; CI uses a `postgis/postgis` service). Same isolation guarantees, simpler.
2. **Packages are consumed as TypeScript source** (no build step): Next uses `transpilePackages`, Metro resolves workspace TS directly (verified by `expo export`).
3. **`@rekebo/config` ESLint** omits `eslint-config-next`; Next 16 no longer ships `next lint`, so we run ESLint directly.
