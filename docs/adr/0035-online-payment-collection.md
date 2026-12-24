# ADR-0035: Online payment collection: provider port, sandbox, callbacks and ledger postings

Status: accepted (Sprint 16). Builds on [ADR-0013](0013-payments-and-ledger.md) and
[ADR-0032](0032-billing-manual-mobile-money.md).

## Scope
An owner can pay a **subscription invoice** by approving a mobile-money prompt. This is Rekebo's own
revenue: no customer or third-party money is collected or held. Deposits, reconciliation against
settlement files and automated refunds are Sprint 17. Manual mobile money stays as the fallback.

## Provider port
`app/core/payments.py` defines `collect`, `status` and `parse_event`. `PSP_PROVIDER=none` (default)
switches the feature off. The only adapter is a **sandbox** that moves no money; the app refuses to
start with it in production. No licensed aggregator is integrated yet (long-lead item L-08).

## Attempts
1. An attempt (`payment_intents`) is committed **before** the provider is called, and no database lock
   is held during any provider call.
2. One open attempt per invoice (partial unique index). While it is open the invoice cannot be paid
   by hand, cancelled, voided by the sweep, or cost the shop its plan.
3. A provider fault means **unknown**, never failed. An attempt expires only after the provider has
   answered and still has nothing.
4. At most `PSP_HOURLY_LIMIT` prompts per shop per hour: a prompt lands on a real person's phone.
5. Only the last four digits of the payer's number are stored, for 90 days.

## Callbacks and status checks
`POST /v1/webhooks/psp/{provider}` verifies the signature (with a five-minute window), stores the
normalised event once per provider event id, queues it and returns 200. The worker also checks open
attempts on a backoff, so a lost callback does not lose a payment. Both paths end in one function that
locks the invoice, then the attempt.

## Books
| Event | Debit | Credit |
|---|---|---|
| Payment applied | `psp_clearing` | `receivable` |
| Provider fee | `psp_fees` | `psp_clearing` |
| Money that cannot be applied | `psp_clearing` | `unapplied_receipts` |
| Staff apply it later | `unapplied_receipts` | `receivable` |
| Staff record a refund | `unapplied_receipts` | `psp_clearing` |

The ledger's unique `(ref_type, ref_id, account, direction)` makes each posting happen once.

## Money that does not fit
A wrong amount or currency, an invoice already paid or cancelled, or one the shop also claims to have
paid by hand, is never applied automatically. It goes to a staff queue. Money in a currency other than
the invoice's is queued but not booked.

## Mobile app
In-app payment stays behind `MOBILE_BILLING_PAYMENTS_ENABLED` (app-store billing policy, H-55).

## Not done
A real aggregator adapter, settlement import and reconciliation, automated refunds, deposits, a
tax invoice (the receipt is not one).
