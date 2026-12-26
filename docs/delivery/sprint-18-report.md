# Sprint 18 report: Payments III and commission

- Branch: `feat/S18-commission-payouts-stage-gate` · Design: [ADR-0037](../adr/0037-commission-payouts-stage-gate.md)

## Sprint 17 check
The money-related backend tests (82) passed on `main` before work started and no missing wiring was
found in the deposit code read. This was not a full audit. One older stand-in was fixed: attribution
counted any earlier approval instead of a completed job.

## Built
- Commission on released deposits, off by default, frozen per deposit, with terms acceptance.
- Payout reports with CSV export for shops and staff.
- Attribution audit, challenges, recorded give-backs.
- Stage 6 gate.
- Web and mobile: terms, the cut shown before asking, per-repair view and challenge, payouts, staff
  commission screen, notices. CSV is downloaded on web and shared on mobile; the staff export is web only.
- Upgrade slot: Python lockfile refresh and JavaScript patch releases. No Expo, React or major jump.
- Migration 0020 (expand only).

## Checks (sandbox)
- Backend: 443 tests in batches; ruff, mypy, import-linter clean.
- Web: 196 tests, typecheck, lint, production build, size budgets.
- Mobile: 173 tests, typecheck, lint, Android export, bundle 4538 KB (budget 4800 KB).

## Open
- **M7 is not met.** Only the sandbox provider exists, so no money has moved.
- `pip-audit` reports Pillow 13.0.0 (CVE-2026-137940); no newer release was available. CI is likely to fail on it.
- `pnpm audit` advisories in mobile test tooling were not fixed.
- A real provider adapter must honour `commission` on releases.
- Rolling migration 0020 back after commission was charged leaves its ledger entries, so the books
  check would report a difference. Switch `COMMISSION_ENABLED` off instead.
- New Kinyarwanda strings are `[rw-todo]`. Terms need legal review.
- Not run: Playwright, Maestro, Lighthouse, real devices, `oasdiff`.
