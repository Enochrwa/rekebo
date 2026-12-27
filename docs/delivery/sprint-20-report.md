# Sprint 20 report: Second-Life II

Branch `feat/S20-second-life-trade-in`. Design: [ADR-0039](../adr/0039-trade-in-and-device-value.md).

## Sprint 19 check
Screens, push routes and notice links were in place. Gap fixed: the listing forms had no device model picker, so listings without a Passport carried no model. A model of another category is now refused.

## Delivered (backend, web, mobile)
- Trade-in and upgrade requests, shop offers, post-inspection revision, Passport hand-over, hourly expiry sweep, notices and push.
- Device Value Tracker for owners; the same ranges as a price guide for shops.
- Resale value in shared Passport links.
- "List it for sale" after a shop receives a device.
- Completed trade-ins in staff listing numbers; data export and erasure.
- Migration 0022 (expand only). Its downgrade deletes share links whose only scope is `value`.

## Not done or not verified
- Nothing run in a real browser or on a device; Playwright, Maestro and the oasdiff check were not run.
- No photos on trade-ins.
- Kinyarwanda is marked `[rw-todo]`.
- `pip-audit` still reports Pillow (CVE-2026-137940), as in Sprint 18.
