# Sprint 21 report: Fleet

Branch `feat/S21-fleet`. Design: [ADR-0040](../adr/0040-fleet-organisations.md).

## Sprint 20 check
Screens, routes and notices were in place. Gap fixed: when an owner accepted a trade-in offer, the shops whose offers lost were not told.

Also fixed, found in review: a shop's in-app notice reached only the first owner or manager of the shop (affects S19 and S20 notices too).

## Delivered (backend, web, mobile)
- Organisations with roles, phone invitations and departments; staff verification, device limits and Stage 7 numbers.
- Device register: add, edit, search, dispose, hand over and receive by Passport code.
- Bulk import with a check run and per-row errors (`parseFleetSheet`, shared by web and mobile).
- Group requests, shop quotes per device, award, work reports, confirmation, expiry and automatic confirmation in the hourly sweep.
- Reports by department and kind, a repeat-repair list and CSV export.
- Notices and push for both sides; data export, erasure and a deletion blocker for the only admin.
- Migration 0023 (expand only, apart from refreshing the reserved shop address check to add `fleet`).

## Not done or not verified
- Nothing run in a real browser or on a device; Playwright, Maestro and the oasdiff check were not run locally.
- No Cheki (S22).
- Mobile imports by paste only (no file picker) and shares CSV exports as text.
- The Android bundle is 4,733 KB of a 4,800 KB budget.
- Kinyarwanda is marked `[rw-todo]`.
- The Stage 7 gate (ten institutions) needs real institutions.
