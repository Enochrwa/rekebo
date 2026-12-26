# ADR-0037: Commission on released deposits, payout reports and the Stage 6 gate

Status: accepted (Sprint 18). Builds on [ADR-0036](0036-deposits-reconciliation.md) and
[ADR-0022](0022-honest-quote.md).

## When commission is charged
- Only on the part of a deposit **released** to a shop, and only if the quote snapshot says
  `platform`. Refunds, shop-owned customers and payments outside the platform cost nothing.
- `COMMISSION_ENABLED` is off by default and needs `PSP_HOLDS_ENABLED`. `COMMISSION_BPS` is 200.
- The rate and basis are written on the deposit when the shop asks for it and a database trigger
  refuses to change them. Switching on never touches earlier deposits.
- The shop owner accepts the terms (version and rate) before a deposit that would carry commission.
  A new version or rate asks again.
- Worked out on the running total of a deposit's releases and rounded down, so splitting a payout
  never changes the amount.

## How the money moves
The release instruction carries `commission`. The provider adapter **must** pay the payee
`amount - commission` and settle the commission to Rekebo. Rekebo never holds the customer's money.
The ledger books `psp_clearing` (debit) against `commission_revenue` (credit). The hourly books check
and reconciliation (optional `commission` column) cover it.

## Attribution
A repeat customer is now one with a **completed** job at that shop in the previous 12 months, as PRD
§5.1 says (basis `completed_job_12m`). Before S18 an earlier approval counted
(`repeat_customer_12m`), a stand-in from before tickets existed. Old snapshots are not rewritten.

The audit rechecks each snapshot's hash and flag and every commission charged. It runs on demand and
hourly, over the last 400 days and at most 2,000 approvals. `rule_mismatch` is only a prompt to look:
a guest who later signs in can bring history nobody knew at approval.

## Challenges
An owner or manager may challenge a repair once. Releases are charged as usual while it is open.
Staff with `billing.manage`, not members of the shop, decide. If upheld, later releases carry no
commission and what was taken is sent back by hand in the provider's dashboard, then recorded.

## Stage 6 gate (M7)
Completion above 90% of finished repairs that had money on hold, disputes below 2% of them (at least
30 repairs, otherwise "not enough data"), books agreeing, a reconciliation in the last 7 days with
nothing open, no stuck money, no attribution fault and a real provider. A person still decides.

## Not decided here
VAT on commission and tax invoices (a payout statement is neither), and the legal wording of the terms.
