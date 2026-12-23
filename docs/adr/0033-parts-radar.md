# ADR-0033: Parts Radar I — suppliers, a separate parts list, and last-confirmed time

- Status: accepted · Date: 2026-12-23 · Sprint 14 · Builds on [ADR-0003](0003-multi-tenancy-shared-schema-rls.md), [ADR-0005](0005-truth-labels.md), [ADR-0023](0023-repair-tickets-evidence-reviews.md)

## Context
Technicians lose days finding a part. PRD E14: a supplier lists stock, a technician searches by model and part, and sees when the listing was last confirmed.

## Decisions
1. **A supplier is a shop with an approved supplier profile**, not a new account type. The owner applies; staff with `suppliers.manage` (admin, moderator, second step required) approve, reject with a coded reason, or suspend. A supplier may prepare their list while pending; nobody else sees it until approval.
2. **Parts live in their own tables (`supplier_parts`), not in `catalog_items`.** A trade listing needs a part grade, SKU, warranty and many compatible models; it is not public and must not count against the shop catalogue limit or appear in public search.
3. **Part grades are the quote's six grades** (`app/core/part_grades.py`), so "genuine" or "used" means the same from radar to quote.
4. **Every save or "Still correct" sets `last_confirmed_at`.** Fresh up to 7 days, ok up to 30, stale after; unconfirmed for 90 days is hidden. Approved suppliers get one reminder a week for listings quiet for 14 days.
5. **A report from another shop is a flag, not a verdict.** It shows on the result and to the supplier until the supplier confirms or edits that part; "confirm all" skips reported parts.
6. **Nothing is public.** Search needs membership (owner, manager, technician) of an active shop. A shop never sees its own parts in results. 120 searches per shop per hour.
7. **Demand signal without names.** A first-page search for a chosen model records at most one row per shop, model, part type and day. Approved suppliers see only how many shops found nothing in the last 30 days. Rows are deleted after 90 days.
8. **RLS:** all six tables are forced; a shop reads its own rows and only the system context writes. Cross-shop reading happens in the service after the membership check.

## Not in this sprint
Reservations and requests to several suppliers, the Recommendation Engine and Repair-or-Replace Advisor (S15); supplier plans and fees; delivery; part photos.
