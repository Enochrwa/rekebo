# ADR 0026 — Disputes, Technician Passport, weekly summary, data rights (Sprint 8)

- Status: accepted · Date: 2026-12-20 · Sprint 8 · Builds on [ADR-0013](0013-payments-ledger-entitlements.md) (no funds held), [ADR-0025](0025-device-passport.md)

## Context
Sprint 8 closes milestone 3. Four things need rules that are hard to change once real people use them: what a dispute is and what it can decide, who owns a technician's record, what a shop is told every Monday, and what "delete my account" means when other people's records depend on yours.

## Decisions

**Disputes (S8-03)**
1. **A dispute is about one ticket, and it freezes the facts.** Opening a case stores an *evidence bundle* (approved quote's SHA-256, ticket timeline, evidence photos by stage, warranty terms, linked Device Passport code) and its own SHA-256. Neither side can change the repair afterwards and change the case with it.
2. **No money moves.** Rekebo holds no funds (ADR-0013). The outcome is a recorded, non-binding decision: `agreed`, `customer_favoured`, `shop_favoured`, `shared`, `no_response`, `withdrawn`. It feeds the dispute-rate gate (< 2 %).
3. **Either side can open one**, with its own list of reasons (a shop can open one about a customer who never collects). Customers: while the repair is in progress, or after collection for max(30 days, warranty). Shops: when ready, or within 30 days of collection. One open case per ticket.
4. **States:** `open` → `in_mediation` → `proposed` → `resolved` (or `withdrawn`). The other side has 3 days to answer; silence sends the case to mediation anyway. Target: a decision within 7 days. A proposal both sides accept resolves as `agreed`; one "no" returns it to the mediator; a proposal nobody answers for 14 days closes as `no_response`.
5. **The case file is append-only.** `dispute_events` has no UPDATE or DELETE for the app role. Staff-only notes are `visibility = 'staff'` and the row-level-security policies for shops and customers cannot read them.
6. **Mediators claim cases.** Only the claiming mediator can write, propose or decide; claim and decision are audited. Staff see "account" or "guest" for the customer, never a phone number.

**Technician Passport (S8-02)**
7. **The profile belongs to a person, not a shop.** Jobs are never entered: they are counted from collected tickets assigned to that user (`tickets.technician_user_id`), so the record follows the person between shops. Job counts carry the label *measured*; a rating average appears only from 3 reviews; "on time" only from 5 timed jobs.
8. **Credentials are *reported* until staff verify them** (*inspected*). Rejected ones are not shown. The page never carries a customer, a phone number or an amount.
9. **A profile starts hidden.** The person decides when the link works. A shop may endorse only someone who is on its team (a membership); it withdraws its own endorsement.

**Weekly summary and attribution (S8-04)**
10. **Counts and sums over the shop's own records**, written once per shop per week (unique key), on Monday morning Kigali time for the week that just ended, only for shops with activity. Customers are `count(DISTINCT …)`. The WhatsApp message and the stored row say the same numbers. Topic `shop_summary` can be switched off.
11. **Attribution is read from the quote snapshot** written at approval (platform or shop-owned, with its basis), never recomputed.

**Data-subject rights (S8-05)**
12. **Export** is a JSON bundle built from every table that carries the person's id or customer reference, with secrets, hashes and encrypted identifiers left out. It is kept in the database for 7 days, then wiped. One at a time per 24 hours.
13. **Erasure has a 14-day way back.** Blockers (an open repair, an assigned repair, an open dispute, being the only owner of a shop) stop the request and are shown to the person. At the end, in one transaction: name, identifiers, sessions, preferences, in-app notices, message text and photos, notes, share links, free-text on requests, review text, membership and technician profile are removed; opt-ins are *revoked* (the ledger is evidence); the person's devices are closed with a disposal event; the user row stays as `deleted`.
14. **What stays, without an identity:** repair tickets and signed quote snapshots (warranty and tax), review ratings, the audit trail, the consent ledger and the passport chains. They keep an opaque `u:<uuid>` that points at no one once the identifiers are gone. This is pseudonymous, not anonymous; the retention table in `docs/architecture` says why each is kept.

## Consequences
- A disposed device frees its IMEI, so a buyer can register it afresh; the old chain stays under its old public code.
- Erasing an account whose phone is reused later creates a new, unrelated account.
- An erasure that cannot finish (a new open repair appears in the grace period) waits rather than half-runs.
- Mediators are people: the 7-day target needs a rota before the pilot grows. The queue sorts by deadline and shows overdue cases.
- Directed transfers (to a named phone) and notifying a seller when a transfer is accepted are not in this sprint.
