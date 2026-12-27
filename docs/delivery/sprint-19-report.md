# Sprint 19 report: Second-Life I

## Delivered

| Area | What |
|---|---|
| Backend | `marketplace` module, migration 0021, grading rules, reports and moderation, verified-sale counting, reminders, push and in-app notices, data export and erasure of reports |
| Web | `/marketplace`, listing page, shop "Sell devices", staff "Listings" |
| Mobile | Browse, listing page, shop selling desk, staff moderation |
| Shared | Grade rule in `@rekebo/validators` with cases shared with the server; en and fr copy; rw placeholders |

## Sprint 18 check before starting

Backend tests (443), static gates and the mobile tests passed on `main`. Every Sprint 18 endpoint
had a web screen; the staff commission export is web only. M7 is still not met (sandbox provider only).

## Verification (27 Dec 2026, local container)

| Check | Result |
|---|---|
| Backend tests (PostgreSQL 16 + PostGIS, Redis, run in batches) | 475 passed |
| Ruff, format, mypy, import-linter | pass |
| Migration 0021 upgrade, downgrade, upgrade | pass |
| Web tests / mobile tests | 199 / 179 passed |
| Package tests, typecheck, lint, API client check, i18n parity | pass |
| Web production build and size budgets; Android export | pass |

Not done: CI on GitHub, a run on a real phone or in a real browser, load testing.

## Known limits

See ADR-0038. Also: no price sorting, no saved listings, the moderation queue shows the newest listings first.
`alembic check` reports older differences for billing and payment tables that this sprint did not change.
