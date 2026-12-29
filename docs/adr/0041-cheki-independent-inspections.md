# ADR-0041: Cheki independent inspections

Status: proposed (needs founder review). Sprint 22.

## Context
S22 asks for inspector onboarding, checklists and a fee split in the ledger. S19 shows shop self-checks as
`reported`; a buyer needs a check by somebody with no interest in the sale. Rekebo never holds customer money
(ADR-0013).

## Decision
- **Inspectors** are people, not shops. Staff approve them for 365 days, per district and device kind. Changing the
  displayed name or adding a kind needs a new approval.
- **Checklists** are versioned data per kind (phone, computer, tv, generic). A job keeps the version it was booked with.
- **Outcome** is a pure rule, mirrored in `packages/validators` against one fixture: a failed essential item or three
  faults give D/fail; one or two faults give B/C; mostly unchecked is never "pass"; a mismatched device always fails.
- **Reports are immutable** (database trigger), hashed, publicly verifiable by code, valid 30 days, and stop showing
  on a listing when its declared details change. Truth label: `inspected`.
- **Money:** the customer pays the inspector directly (mobile money or cash). The ledger books Rekebo's share as
  `inspector_receivable` against `inspection_revenue`, and records the inspector's share as a memorandum pair.
  Staff record the inspector's payment of the share. An inspector owing more than a limit gets no new jobs.
- **Conflicts:** nobody inspects their own request or their own shop's listing; staff cannot decide their own cases.
- **Quality:** random audits and complaints. Two failed audits or two upheld complaints in 90 days suspend the
  inspector. An upheld complaint voids the report and reverses the split.
- **Privacy:** phone numbers are given at booking and application and shown only to the other side of an accepted job.

## Consequences
- Rekebo carries the risk of an inspector not paying the share; the owed limit caps it.
- Payment is attested by the inspector, not verified by a provider.
- No inspection photos yet.
