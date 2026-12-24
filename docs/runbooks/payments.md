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
