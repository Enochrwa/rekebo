# Payments (S16)

## Switch on or off
`PSP_PROVIDER=none` turns online payment off; manual mobile money keeps working. Do this first if the
provider misbehaves. With `none`, open attempts are no longer checked: settle them from the provider's
dashboard before switching off for long. `sandbox` is refused in production.

## "Money received but not applied" (admin billing)
| Reason | Usual action |
|---|---|
| Amount does not match | Refund in the provider's dashboard, then record the refund ID |
| Invoice already paid | Refund and record |
| Invoice cancelled | Refund and record |
| Shop also says it paid by hand | Check the MoMo statement. One payment: apply this one and reject the hand claim. Two: confirm the hand claim and refund this one |

Never record a refund before the money has been sent back. Nobody decides for a shop they belong to.

## "Waiting for the payer" does not clear
Press **Ask the provider**. An attempt is only expired once the provider answers; while it is
unreachable the attempt stays open and the shop keeps its plan.

## Callbacks failing
`403 webhook.bad_signature`: wrong `PSP_WEBHOOK_SECRET` or a server clock more than five minutes out.
Events that fail processing are in `dead_letters` with topic `payments.event`; status checks will
still settle the attempt.

## Books
Admin billing shows balances. `psp_clearing` is what the provider owes Rekebo; compare it with the
provider's settlements by hand until Sprint 17. `unapplied_receipts` should be zero when the queue is
empty.

## Deposits (S17)
`PSP_HOLDS_ENABLED=true` switches them on; `PSP_PROVIDER` must be set. Switching off stops new
deposits only. Never unset the provider while money is held.

**A release or refund failed** (staff money queue): check the reason in the provider's dashboard
first. Retry from the queue only if the provider shows no movement for that `MOV-` reference.

**A decided case still holds money**: open the case, agree the split with the decision, share it once.

**Books mismatch** (`books_mismatch` in logs, or the books check is red): stop settling and retrying,
compare `money_transfers` with `ledger_entries` for the deposit, and escalate. Never edit ledger rows.

**Reconciliation**: daily, paste yesterday's settlement CSV in admin billing and close each difference
with a note. `missing_here` means money moved that Rekebo does not know about: treat as urgent.

## Commission (S18)
**Switch on:** a real provider that splits releases, legal review of the terms, then
`COMMISSION_ENABLED=true` with `PSP_HOLDS_ENABLED=true`. Owners accept the terms before their next
platform deposit. **Switch off:** new deposits carry nothing; deposits already asked for keep their rate.

**Do not roll migration 0020 back** once commission has been charged.

**A shop challenges a charge** (admin commission): check whether the customer had a collected repair
there before, or was served at the counter. If upheld and money is owed, send it in the provider's
dashboard first, then record its reference. Never record before sending.

**Attribution fault** (`attribution_fault` in logs): stop, do not edit snapshots or ledger rows,
compare the transfer with its quote snapshot and escalate. Give money back through a challenge.

**Stage 6 gate:** read it weekly. "Not enough data" is not a pass.
