# ADR-0042: Field-agent payouts

Status: accepted (Sprint 23)

## Decision
- A shop earns its onboarding agent one flat amount, once, when it is claimed by someone else,
  verified, active, and has sent a quote or opened a job in the last 30 days. Nobody earns for a
  shop they are a member of.
- The hourly sweep accrues and, for earlier months, builds one payout per agent. Staff approve,
  send the money by mobile money (CSV for a bulk upload), then record the reference.
- Shops that lose verification or are suspended before approval are withdrawn. Paid money is not
  clawed back.
- Ledger: accrual debits `agent_commission_expense`, credits `agent_payable`; payment debits
  `agent_payable`, credits `momo_clearing`. The money is Rekebo's own, never customer funds.
- Nobody can approve, pay or cancel their own payout. One admin may both approve and pay.

## Not done
No disbursement API is called: none is contracted, and sending money without a person looking is a
later decision.
