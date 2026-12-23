# Sprint 14 report — Parts Radar I

- Branch: `feat/S14-sprint-14` · Date: 2026-12-23 · Design: [ADR-0033](../adr/0033-parts-radar.md)

## Sprint 13 check
API, sweep, web and mobile were wired. One defect found and fixed: the in-app notices "pilot ends on {date}" and "free month: {count} of {target}" (and the warranty reminder's date) were never given `date` or `target`, on web or mobile. Both now pass them, with tests.

## Delivered
| Area | What |
|---|---|
| Backend | Migration `0016` (expand only; downgrade and re-upgrade run): supplier profiles, parts, compatible models, reports, demand, search limit; three new part categories; `parts` module and API; weekly confirm reminder; alerts, push copy and routes; audit of applications and decisions |
| Web | Shop tabs **Find parts** and **Supply parts**; `/admin/suppliers` |
| Mobile | The same three screens, alert routing |
| Asked for by the plan | Supplier onboarding, parts catalogue with compatible models, last-confirmed timestamps |
| Beyond the plan | Technician search with distance, call and WhatsApp; wrong-listing reports; paste-a-price-list import matched by SKU; "what shops are looking for"; confirm-all; automatic hiding of old listings |

## Checks (sandbox)
Backend tests, ruff, mypy, import-linter; web tests, typecheck, lint, build, size budgets; mobile tests, typecheck, lint, Metro export, bundle budget; validators, api-client and i18n parity.

## Not done
- Playwright, Maestro, Lighthouse, real devices, `oasdiff`, `pip-audit`.
- No Kinyarwanda review: most new strings are `[rw-todo]`.
- No supplier yet: the Stage 5 gate (50 suppliers) is a field task (H-58).
- `alembic check` still reports older differences between models and migrations (not from this sprint's tables).
