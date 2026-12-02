# Sprint 0 report (Dec 2, 2026 — work started ahead of the Dec 7 calendar start)

## Status by task

| Task | Status | Evidence / what remains |
|---|---|---|
| S0-01 Repo hygiene | **Partly done** | Dependabot, PR/issue templates, CODEOWNERS, gitleaks workflow, pre-commit config in repo. **You must enable branch protection on `main` in GitHub settings** (required checks: `backend-ci`, `web-ci`, `mobile-ci`, `secrets-scan`; linear history; no force-push). commitlint deferred to S1 |
| S0-02 Pin versions | **Done** | ADR-0001 addendum |
| S0-03 Monorepo scaffold | **Done** | pnpm + Turborepo; `expo export` bundles the app with workspace packages |
| S0-04 Backend scaffold | **Done** | FastAPI app factory, settings, structlog + PII scrubber, problem+json, request-id, `/v1/meta/{health,ready,client-config}`, import-linter (3 contracts kept), mypy strict clean, 11 tests |
| S0-05 DB foundation | **Done** | UUIDv7, base/mixins, Alembic baseline migration, roles (`migrator`/`app`/`admin`), `set_rls_context`, **RLS probe test proving isolation + fail-closed + WITH CHECK**, CI guard that fails if a `business_id` table lacks forced RLS |
| S0-06 CI | **Written, not yet run** | `backend-ci`, `web-ci`, `mobile-ci` run the same commands that pass locally; first GitHub run may need small fixes (action versions, oasdiff image) |
| S0-07 Frontend + mobile scaffold | **Done** | Next production build OK; locale negotiation verified (fr/en/rw); Expo screen renders tagline + Truth Label |
| S0-08 Packages | **Done** | `design-tokens` (generated Tailwind theme), `i18n` (rw/en/fr + parity check), `validators` (phone, slug+reserved list, money, public code, IMEI Luhn), `api-client` (generated from OpenAPI; adds client/locale/auth/idempotency headers) |
| S0-09 Hosting decision | **Needs you** | Requires quotes from TrAC My.cloud, PAIX, Africa Data Centres, MTN/Liquid. Template below |

## S0-09 hosting memo (fill in)

| Provider | Contact | VPS spec quoted (vCPU/RAM/disk) | Monthly price | S3-compatible storage offered? | Backup site option | SLA | Notes |
|---|---|---|---|---|---|---|---|
| TrAC My.cloud | | | | | | | |
| PAIX Kigali | | | | | | | |
| Africa Data Centres (KGL1) | | | | | | | |
| MTN / Liquid | | | | | | | |

Minimum for staging: 2 vCPU, 4 GB RAM, 80 GB SSD, Ubuntu LTS, root access, static IPv4, private networking if possible.

## Not verifiable in the sandbox
Docker (compose files and the `Dockerfile` are written but unbuilt), GitHub Actions runs, the `postgis/postgis:17-3.5` image tag, Android device rendering.

## Measured so far
Backend: 11 tests, mypy strict 0 issues. Web: build OK, 1 + 11 package tests. Mobile: 1 test, Android bundle 2.5 MB (Hermes bytecode, includes router).

## Velocity calibration
Sprint 0 planned 24 points. Record actual hours at the Dec 18 retro and update `sprint-plan.md` capacity.
