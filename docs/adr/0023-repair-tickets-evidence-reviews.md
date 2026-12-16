# ADR 0023 — Repair tickets, evidence and reviews

- Status: accepted · Date: 2026-12-16 · Sprint 6

## Context
After a customer approves a quote the repair has to be trackable by both sides, provable with photos,
and able to produce reviews that cannot be bought or invented.

## Decisions
1. **One ticket per approved quote**, opened inside the approval transaction (`tickets.service.open_for_approval`, plain data, so `tickets` never imports `quotes`). A failed approval can never leave a ticket, and an approval always has one.
2. **State machine in pure code, enforced again in the database.** Moves are validated in `tickets/service/pure.py`; a trigger freezes the agreed terms (price, promise, warranty) and refuses changes after a final status. `ticket_events` is append-only (UPDATE/DELETE/TRUNCATE blocked).
3. **Optimistic concurrency.** Shop moves need `If-Match`; a stale tab gets 412 and reloads.
4. **Only the customer confirms collection.** Shops can mark "handed over"; the customer confirms, or an auto-close sweep does after 7 days with basis `auto`. Auto-close starts the warranty but never opens the review gate.
5. **Evidence is private.** Photos are attached by stage (received, diagnosed, parts, repaired, tested, handover), served by short-lived signed URLs; at least one is needed before `ready`.
6. **Reviews need proof:** customer-confirmed collection, at least one evidence photo, within 30 days; one per ticket; content frozen by a trigger. A shop replies once and cannot delete; only moderators hide. Reports are visible to the reporter and staff only. Reviewers are never named.
7. **Warranty starts at collection.** The card is labelled **"Job summary · Not a tax receipt"** (PNG/PDF with QR to `/w/{code}`) until the accountant confirms receipt rules. The public page shows nothing about the customer.
8. **Notifications** use the customer's chosen channel and topic `repair_updates`, through the existing outbox.
9. **Insights v0 are plain counts** over a window; nothing is predicted or scored.

## Consequences
Tickets and reviews are two new modules behind the import contracts. Every new table has RLS and appears in the tenant-isolation test. Kinyarwanda strings use the `[rw-todo]` convention until reviewed.
