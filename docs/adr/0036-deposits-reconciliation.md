# ADR-0036: Deposits held by the payment provider, dispute settlement and reconciliation

Status: accepted (Sprint 17). Builds on [ADR-0013](0013-payments-and-ledger.md) and
[ADR-0035](0035-online-payment-collection.md). For held deposits only, it replaces the
"no money moves" rule of [ADR-0026](0026-disputes-technician-passport-data-rights.md).

## Who holds the money
The licensed provider does. Rekebo records and instructs (`collect` with `hold`, then `release` or
`refund`). The ledger carries a memorandum pair, `psp_hold` and `hold_obligation`, so the books can be
checked against what the provider holds. It is never Rekebo's money. Rekebo bears the provider fee
until commission exists (S18, [ADR-0037](0037-commission-payouts-stage-gate.md)).

## Rules
The principle: either side may give money up, neither can take it alone.

- A shop owner or manager asks, for the `parts` or `completion` milestone. All deposits together stay
  within the approved quote; `parts` within `HOLD_PARTS_MAX_PERCENT` (70).
- Only a signed-in customer on their own repair can pay or release early.
- `completion` is released at confirmed (or automatic) collection. `parts` is also released
  `HOLD_RELEASE_GRACE_HOURS` (48) after the repair shows parts ordered **and** carries a parts photo.
- The shop may refund all or part at any time.
- A cancelled repair refunds everything still held.
- Releases are paid to a shop **owner's** verified sign-in number. No payout number is typed in.
- Money that arrives wrong, twice or late is refunded automatically.

## Disputes
An open case freezes release and cancellation refunds. A decision moves nothing by itself: staff with
`billing.manage`, not members of the shop, split the held amount once. A withdrawn case unfreezes it.

## Delivery guarantees
Every instruction is a `money_transfers` row committed before the provider is called, with a
reference the adapter **must** treat as an idempotency key. The deposit row is locked while amounts are
decided, and a database check refuses `released + refunded > funded`. A refused release or refund is
never retried by itself: it goes to the staff queue. Silence from the provider means unknown.

Limit: a case opened in the instant between the worker's last check and the provider call does not
stop that release.

## Reconciliation
Staff paste the provider's settlement CSV (`reference,type,status,amount,fee,currency`, up to 31
days). Differences are stored and closed with a note; reconciliation never changes the books. The
hourly sweep also checks the ledger against the deposit and review rows (`books_mismatch`).

## Switch
`PSP_HOLDS_ENABLED` is off by default. Off stops new requests and payments only: money already held
can still be released or returned while `PSP_PROVIDER` is set.
