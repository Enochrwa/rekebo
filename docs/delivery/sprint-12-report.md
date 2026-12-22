# Sprint 12 report — Intelligence v1 and upgrade slot

- Branch: `feat/S12-sprint-12` · Date: 2026-12-22 · Design: [ADR-0031](../adr/0031-intelligence-v1.md) · Retro: [retro-s0-s12.md](retro-s0-s12.md)

## Sprint 11 check
Two wiring gaps found and fixed (web and mobile):
1. Data export/delete asks for a second step, but the privacy screens offered no way to give it.
2. The privacy notice and terms were not linked from the app.

## Delivered
| Item | What |
|---|---|
| S12-01 | Model profiles, curation (web `/admin/models`, permission `models.curate`, audited), public `/devices` and `/devices/{slug}`, "Know your device" on web and mobile |
| S12-02 | `TruthLabel` on web and mobile; OpenAPI contract test; label legend on `/devices` |
| S12-03 | Guided health check with optional screenshot, recorded as Reported |
| S12-04 | Opt-in warranty and battery reminders: hourly scheduler, inbox, push, WhatsApp/SMS where allowed, dismiss |
| S12-05 | Impact estimate for owners, shops and the public |
| S12-06 | Python lockfile refresh; JavaScript patch/minor upgrades (releases at least 14 days old). No major/SDK jump |
| S12-07 | Retro |
| Mobile parity | Model curation (curators, behind the second step), screenshot viewer, warranty lead time |
| Extra | Per-model repair statistics; export and erasure cover the new data |

Migration `0014` is expand-only; downgrade and upgrade were run.

## Checks (sandbox)
- Backend: 377 tests passed across four batches, then one more added with a reminder fix (the intelligence tests were rerun). ruff, mypy, import-linter clean; OpenAPI and client current.
- Web: 169 tests, typecheck, lint, production build, size budgets.
- Mobile: 146 tests, typecheck, lint, Metro export, bundle 4327 KB (budget 4800 KB).

## Open
- `pip-audit`: one Pillow 13.0.0 advisory (CVE-2026-137940); no newer release was available.
- `pnpm audit`: high advisories in mobile build/test tooling (`plist`, `parse5`), plus moderate ones.
- Not run: Playwright, Maestro, Lighthouse, real devices, `oasdiff` (no paths were removed; existing schemas unchanged on comparison).
- New Kinyarwanda strings are `[rw-todo]`, except the reminder push text, which needs review.
