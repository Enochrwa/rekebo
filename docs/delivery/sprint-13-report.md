# Sprint 13 report — billing and entitlements live

- Branch: `feat/S13-sprint-13` · Date: 2026-12-23 · Design: [ADR-0032](../adr/0032-billing-manual-mobile-money.md)

## Sprint 12 check
Wired: API, sweep, web (including the public `/devices` pages in the Pages Router) and mobile. One weakness fixed: a single failing reminder rolled back its whole batch; each now has its own savepoint.

## Delivered
| Area | What |
|---|---|
| Backend | Migration `0015` (expand only, downgrade run): accounts, subscriptions, invoices, guarantee months, ledger; billing API; hourly renewal, lapse and guarantee sweep; alerts and push copy |
| Web | `/pricing`, shop **Plan** tab, `/admin/billing` (queue, price, settings, pilot notice, trial balance), premium subdomain |
| Mobile | Shop plan screen (payment behind a flag), admin payment queue, alert routing |
| Extra | Self-approval ban, transaction-ID reuse ban, trial balance, idempotent invoice and payment calls |

## Checks (sandbox)
Backend tests (in batches), ruff, mypy, import-linter; web tests, typecheck, lint, build, size budgets; mobile tests, typecheck, lint, Metro export, bundle budget; api-client and i18n parity.

## Not done
- Playwright, Maestro, Lighthouse, real devices, real mobile money, `oasdiff`.
- No Kinyarwanda review: new strings are `[rw-todo]`.
- There is still no Dockerfile for the web image that `compose.prod.yml` expects (present before this sprint).
