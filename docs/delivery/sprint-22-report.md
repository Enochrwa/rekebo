# Sprint 22 report: Cheki

Branch `sprint-22-cheki`. Design: [ADR-0041](../adr/0041-cheki-independent-inspections.md).

## Sprint 21 check
Fleet endpoints are used by web and mobile, and push routes and privacy export/erasure cover fleet. Checked by
reading code and running the automated tests, not by hand in a browser or on a phone. Open item found: Jest does not
exit after the mobile tests finish (cause not investigated).

## Delivered (backend, web, mobile)
- Inspector application, approval, renewal and suspension; job board, accept, release, report.
- Versioned checklists, immutable reports, public verification, the report on the listing and in the owner's Passport.
- Fee split and remittances in the ledger.
- Complaints, audits, automatic suspension, staff numbers (Stage 7: inspector audits).
- Notices and push, hourly expiry sweep, data export, erasure and deletion blockers.
- Migration 0024 (expand only, apart from refreshing the reserved shop address check to add `cheki`).

## Not done or not verified
- Nothing run in a real browser or on a device; Playwright, Maestro and oasdiff were not run.
- No inspection photos. Checklists are published through the API only (no editor screen). (Closed in Sprint 23.)
- Inspector payments to Rekebo are recorded on the web only. (Closed in Sprint 23.)
- The Android bundle is 4,790 KB of a 4,800 KB budget: the next mobile feature needs size work first.
- Kinyarwanda, including the seeded checklist labels, is marked `[rw-todo]`.
