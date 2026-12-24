# Sprint 16 report: Payments I

## Sprint 15 check
Part requests, supplier, recommendation, advisor and billing endpoints and push links were traced to
web and mobile screens; no missing wiring was found in what was checked. Found and fixed:
- **The hourly sweep could void an invoice while a payment was being applied to it** (older than S15,
  Sprint 13). The sweep and the cancel action now lock the invoice first.
- **`test_recommendation_follows_the_priority` failed on `main`** in a full run, on a fresh database:
  shops left by earlier tests took its places in the fan-out. The test now asks for a wide fan-out.
- The "no shop means unmatched" test counted messages queued by earlier tests; it now drains first.

## Built
| Area | Backend | Web | Mobile |
|---|---|---|---|
| Provider port and sandbox | yes | | |
| Pay an invoice by phone prompt, live status, failure reasons | yes | yes | yes, behind the billing flag |
| Signed callbacks, status checks, expiry | yes | | |
| Ledger postings, fees, unapplied money | yes | | |
| Staff queue: apply, refund, ask the provider | yes | yes | yes |
| Receipt for a paid invoice (beyond plan) | `paid_at`, `paid_via` | printable page | share |
| Alerts: failed, being checked | yes | yes | yes |

Decisions: [ADR-0035](../adr/0035-online-payment-collection.md). Migration `0018` adds two tables only.
Runbook: [payments](../runbooks/payments.md).

## Not verified
- **No real payment provider.** Everything runs against the sandbox; no money has moved.
- No browser or device run; screens were type-checked, linted, unit-tested and built.
- No end-to-end (Playwright or Maestro) test of paying.
- Kinyarwanda strings are `[rw-todo]`; French wants a native check (H-66).
