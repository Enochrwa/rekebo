# Sprint 8 report — Passport completion, Technician Passport, disputes, data rights (backend + web + mobile)

- Branch: `feat/S8-passport-completion` · Date: 2026-12-20 · Base: `main` with Sprint 7 merged (PR #31)
- Goal: *close milestone 3: a trusted record for devices and technicians, a fair way to settle a disagreement, and the person's control over their data.*
- Design: [ADR-0026](../adr/0026-disputes-technician-passport-data-rights.md)

## Sprint 7 check before starting
Clean `main` passed all 307 backend tests. Checked against ADR-0025 and the Sprint 7 report, route by route:
- **In place and wired:** device registry, encrypted identifiers, hash-chained signed events, nightly verification, public `/p/{code}` and `/s/{token}`, share grants, shop corrections, receipt photos. Web and mobile both call every device endpoint (my devices, register, detail, notes, health, share, dispose, receipts, shop shared devices, link/unlink a repair), and a collected repair writes its `repaired` event through the worker.
- **S8-01 (ownership transfer) was already built in Sprint 7** (48-hour code, accept, cancel, new owner gets the history but not the old owner's notes, price, receipt or grants), with web and mobile screens and a test. Nothing needed fixing, so Sprint 8 spent its time elsewhere. Not done: directed transfers to a named phone and a message to the seller when a transfer is accepted.
- No wiring gaps found in Sprint 7.

## Delivered
| Item | What |
|---|---|
| S8-02 | Technician profile (hidden until the person publishes), credentials *reported* → *inspected* by staff, jobs counted from collected tickets across shops, shop endorsements of team members, public page `/t/{code}` with no JavaScript. Web (`/me/technician`, `/admin/technicians`) and mobile. |
| S8-03 | Disputes for customers and shops: frozen evidence bundle, 3-day answer window, mediation queue sorted by deadline, claim, staff-only notes, proposal accepted by both or declined, decision, sweeps (auto-escalate, auto-close), alerts and WhatsApp templates, dispute-rate metrics. Web (customer panel, shop list/detail, admin queue/detail) and mobile (customer, shop). |
| S8-04 | Monday summary per shop (idempotent), WhatsApp + in-app message, history, live "this week so far", attribution view (platform vs shop-owned jobs and value). Web and mobile. |
| S8-05 | "My data": export (JSON, 7-day download) and delete with blockers, 14-day grace, undo, and an all-or-nothing anonymisation worker. Web and mobile. |

## Beyond the sprint
- **Gate check** `GET /admin/metrics/gate`: weekly active shops (target 30), median first-quote time (< 2 h), registered devices (target 500), service events.
- **Dispute metrics** `GET /admin/metrics/disputes`: opened, open now, overdue, dispute rate against collected repairs, median time to close, closed within target.
- Row-level security tests extended to the new tables; the migration round-trips and `alembic check` reports no drift.

## Verification
- Backend: 317 tests (was 307), including new journeys for disputes (open → respond → claim → notes → proposal → accept; sweeps; eligibility), technicians, summaries, gate, and export/erase (scans the tables that could hold a name or phone). Ruff, mypy and import-linter (22 contracts) clean.
- Web: typecheck, lint, 143 unit tests. Mobile: typecheck, lint, 90 tests. i18n parity: Kinyarwanda strings for new keys are marked `[rw-todo]` for the copywriter, as in earlier sprints.
- Not run: end-to-end browser or device tests, WhatsApp template approval (five new templates need Meta approval before WhatsApp delivery works; in-app alerts work now).

## Known limits and follow-ups
- Mediators need a rota; nothing assigns cases automatically.
- Staff cannot yet attach files to a case; evidence is the frozen bundle plus text.
- Weekly summary computes per shop in one job: fine for the pilot, move to batches beyond a few hundred shops.
- The mobile export hands the JSON to the share sheet as text; a file download needs a file-system dependency.
- Guests (phone-verified, no account) can open and answer disputes on web through the repair page; mobile is signed-in only, as before.
