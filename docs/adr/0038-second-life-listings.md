# ADR-0038: Second-Life I - graded used-device listings

- Status: proposed (made while building Sprint 19; the founder has not reviewed it)
- Date: 2026-12-27

## Context

The sprint plan gives Sprint 19 one line: "Graded A-D listings, seller-declared vs inspected".
Stage 5 is judged on 200 *verified* used-device sales.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Sellers | Shops only | Private sellers need their own contact, consent and moderation design |
| Grades | A-D from a five-answer checklist; the worst answer decides | One rule, testable, same on server and clients (`packages/validators/fixtures/grading.json`) |
| Honesty | A seller may declare worse than the answers support, never better | Stops inflated grades at the source |
| Two grades | Declared (`reported`) and inspected (`inspected`) are stored and shown apart | Truth Labels (ADR-0031) |
| Who inspects | A verified or trusted shop, about its own stock | Independent inspection is Cheki (S22) |
| Inspection validity | Cleared when the seller changes the checklist, declared grade or linked device | It described something else |
| Passport | Optional; only the person who holds the device may link it | Reuses ownership proof |
| Moved devices | A listing is not shown once the linked device changes hands or is disposed | No selling what you no longer hold |
| Freshness | Hidden after 30 days unless confirmed; weekly reminder from day 21 | Stale stock misleads buyers |
| Verified sale | Listing marked sold AND the Passport hand-over accepted by another account | Countable without moving money |
| Reports | Three different people hide a listing until staff decide | Same spirit as review and part reports |
| Money | No checkout or deposit on listings | Buyer pays the shop directly |

## Limits

- The inspector is the seller, so "inspected" is not independent. The screens say "Inspection", not "Rekebo checked".
- A verified sale can be faked with a second account. Treat the Stage 5 number as needing a spot check.
- Photos are public. Sellers are asked to hide personal information; nothing detects it.
- A suspended shop's listings are filtered after the database page is read, so a page can be short.
