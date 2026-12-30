# Sprint 23: secondary cities and scale

## Delivered
- Agent payouts (ADR-0042): accrual, monthly batching, approve, mobile-money CSV, mark paid,
  ledger posting, agent notification; web and mobile screens for staff and agents.
- City operations (ADR-0043): per-district counts, flags, weekly trend, targets, CSV; web
  (view and edit) and mobile (view).
- Read replica routing with lag fallback, heartbeat alert and runbook.
- Kiswahili preparation: translator CSV export and key/placeholder checks.

## Sprint 22 gaps closed
- Reports can carry up to 6 private photos (web and mobile), covered by the report hash and
  removed on the requester's erasure. The public verification page shows only how many.
- Staff edit and publish checklists on the web.
- Admins record inspector fee payments on mobile.

## Not done
- Kinyarwanda is still `[rw-todo]`: it needs a native writer. The Android app now shows plain
  English for those strings (and ships without them); the web is unchanged.
- No checklist editor or CSV download on mobile. New mobile screens have no tests of their own.
- The replica was checked locally against a streaming standby, not in staging.
- No automatic disbursement.
