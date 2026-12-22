# Sprint 11 report — Hardening and launch gate (backend + web + mobile + infrastructure)

- Branch: `feat/S11-sprint-11` · Date: 2026-12-22 · Base: `main` with Sprint 10 merged (PR #34)
- Goal: *the product is safe, observable and recoverable enough to open to the public in Kigali, and everything that needs a person is written down.*
- Design: [ADR-0029](../adr/0029-staff-second-step.md), [ADR-0030](../adr/0030-operations-hardening.md) · People-only work: **[human-tasks.md](human-tasks.md)** · Gate: [launch-checklist.md](launch-checklist.md)

## Sprint 10 check before starting
Read the Sprint 10 report and audited it against the code. The server half and most of the phone half were in place and wired (shop-mode endpoint and badge, push and outbox providers mounted, update nudge, conflict banners on the quote builder, shop quotes, quote compare and ticket screens). **Three defects found and closed:**
1. **Resumable uploads reached only the request outbox.** Shop, catalogue, evidence and device-receipt photos (the shared photo strip) dropped the picked photo on any failure and started a new asset on retake. The strip now keeps the stalled photo and "Try this photo again" resumes the same server asset.
2. **The outbox screen showed raw message keys.** Labels used dotted keys (`request.create`) that the dotted-path lookup can never reach, and the web build logged warnings for them. Keys renamed; the i18n check now fails on dotted keys; a test covers every outbox kind.
3. A stray `//DEL from '@/features/agent/AgentHomeScreen';` line in the tabs layout removed.

## Delivered
| Item | What |
|---|---|
| S11-01 | Internal security review and **automated attack-surface sweep** (every operation anonymous → must refuse; every admin operation as an ordinary user → 403). Response headers, body limit, scrubbing, OpenAPI off in production, step-up for export/delete. 11 findings, 8 fixed, 1 open for the external test: [pen-test-report.md](pen-test-report.md). |
| S11-02 | **Second step for staff.** Authenticator-app codes (RFC 6238, replay-proof), 10 single-use recovery codes, lockout after 5 wrong codes, stamp on the session that survives refresh, staff routes closed until verified (web staff area, agent screens on the phone), admin reset for a lost phone (audited), erasure and RLS covered. Setup, verify, recovery and Security panel on web and mobile. Passkeys deferred ([ADR-0029](../adr/0029-staff-second-step.md)). |
| S11-03 | `/metrics` (per route template, queue and message gauges), GlitchTip error reporting with event scrubbing, one scrubber for logs and events, Prometheus rules, Alertmanager config, Grafana dashboard; tests tie alerts and dashboards to real metrics. |
| S11-04 | Eleven runbooks ([README](../runbooks/README.md)); **restore drill** and **migration rehearsal** scripts, both run for real (below) and scheduled monthly in CI; `revoke_all_sessions.py`; backup heartbeat for the missing-backup alert. |
| S11-05 | Budgets in CI: public pages must ship no client JS, shared JS 167.7 KB gz (ceiling 190), CSS 6.1 KB gz (ceiling 30); Lighthouse config and nightly workflow against staging; `axe-core` rules on the new screens. |
| S11-06 | Production compose (read-only containers, dropped capabilities, no published databases), Caddy edge (hides `/metrics`, docs and OpenAPI), observability compose, onboarding runbook, pinned images, **the missing `gunicorn` dependency** (the image could not have started). |
| S11-07 | Draft privacy notice and terms pages (en/fr, rw placeholders; draft banner until counsel approves), [launch checklist](launch-checklist.md), [support playbook](support-playbook.md), [breach notification templates](ncsa-breach-notification-template.md), **[human-tasks.md](human-tasks.md)** (27 items with owner, blocker and done-when). |

## Drills actually run (sandbox: PostgreSQL 16 + PostGIS)
- Restore: dump → AES-256 encrypt → SHA-256 → tamper detected → decrypt → restore → 79 tables compared, schema `0013`, every row count equal. 2 s restore on a 0.6 MB dump (test data, so timings say nothing about production).
- Migration: restored copy at `0012` → upgrade to `0013` → downgrade one → upgrade; row counts unchanged.
- `revoke_all_sessions.py` on the test database (staff-only and all) with audit rows written.
Logged in [drill-log.md](../runbooks/drill-log.md). The real drill on the Rwanda provider is H-22.

## Checks
- Backend: **364 tests pass** (all suites run in four batches); new: second step (7), attack-surface sweep (4), hardening/scrubbing/metrics (12), infrastructure consistency (6). ruff, mypy and import-linter clean; OpenAPI and generated client regenerated. `pip-audit` clean.
- Web: typecheck and lint clean, **165 tests pass** (second step, legal pages, accessibility rules); i18n parity passes; production build succeeds and `pnpm budget` passes. `pnpm audit --prod`: 4 moderate advisories in mobile build/test tooling (accepted, see report).
- Mobile: typecheck and lint clean, **138 tests pass** (second step on the phone, resumable photo strip, outbox labels).

## Not done / needs a person
Everything in [human-tasks.md](human-tasks.md). The ones that decide launch: external pen test (H-16), NCSA registration (H-10), lawyer approval of the legal text (H-11), vendor authorisations and template approvals (H-12 to H-14), Rwanda hosting and secrets (H-20 to H-25), a real restore drill (H-22), staff enrolment and on-call (H-30, H-31), native Kinyarwanda (H-40), real-device accessibility and low-end checks (H-41).

Also not done, and honest about it:
- **No deploy workflow.** Releases are manual commands until hosts exist (H-26). The `ops-drill` and `web-perf` workflows have not run on GitHub yet (H-27, H-28).
- **Not exercised on a device or browser:** Playwright journeys, Maestro, Lighthouse, screen readers, push, the QR scan with a real authenticator app (the code is verified against the RFC test vector and a TOTP implementation in tests, not against Google Authenticator itself).
- **Media and public Passport:** covered by the existing Sprint 6–9 tests, which pass; no new bespoke tests this sprint, and they are on the external tester's list.
- **Passkeys** deferred; Kinyarwanda strings are `[rw-todo]` placeholders (about 2,150).
- The alert relay (Alertmanager → WhatsApp/SMS to the on-call phone) is configuration only; the relay itself is H-25.
- Docker images were not built here (no Docker in the sandbox); the compose and Caddy files are validated by tests and YAML parsing only.
