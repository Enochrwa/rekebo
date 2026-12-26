# Sprint 17 report: Payments II

## Sprint 16 check
The payment and money-related backend tests passed on `main` before work started, and no missing
wiring was found in the web and mobile calls traced. Gaps fixed along the way, both older than S16:

- A guest who later signed in did not take their repairs, cases or reviews with them.
- `review.hidden` had no handler, so each hidden review left a dead letter.

## Built
- Deposits held by the provider: request, pay, release, refund, automatic milestone release.
- Refunds and splits tied to disputes.
- Automated refunds for cancelled repairs, wrong or late money, and unapplied invoice payments.
- Reconciliation against a settlement CSV, and hourly internal books checks.
- Web and mobile: customer and shop deposit panels, shop statement, staff money queue, push routes.
  Comparing a reconciliation file is web only.
- Migration 0019 (expand only). Decisions in [ADR-0036](../adr/0036-deposits-reconciliation.md).

## Not verified
- No real provider: only the sandbox, so no money has moved.
- No screen was exercised in a browser or on a device; web and mobile have component tests only.
- Kinyarwanda strings are marked `[rw-todo]`.
- Walk-in customers without an account get no deposit notice.
