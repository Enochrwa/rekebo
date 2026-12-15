# Sprint 5 report — Honest Quote (backend + web + mobile)

- Branch: `feat/S5-honest-quote` · Date: 2026-12-14 · Base: `main` with Sprint 4 merged (PR #17)
- Goal: *a customer compares quotes from three shops and approves one; the approved quote is immutable.*

## 1. Sprint 4 check (done first)
Re-run on a clean checkout (Postgres 16 + PostGIS, Redis, Python 3.13): **241 backend tests** passed, plus ruff, mypy and import
contracts. Every Sprint 4 item is present in code and tests: templates and preferences, outbox with
retries and dead letters, requests API with guest OTP and merge, fan-out, shop inbox, opt-in records and
stop links. Nothing from Sprint 4 had to be repaired. Its known gaps (no real provider run, unapproved
WhatsApp templates, no Kinyarwanda) still stand and are carried in `sprint-5-attention.md`.

## 2. Delivered
| Item | Backend | Web | Mobile |
|---|---|---|---|
| S5-01 quote domain: lines, part grade, warranty, validity, states | yes | builder, list, detail | builder, list |
| S5-02 snapshot immutability (privileges + trigger), attribution, sha256 | yes | proof hash shown | proof hash shown |
| S5-03 quote builder, templates from the shop's catalogue | yes | yes | yes |
| S5-04 compare view (five factors) + approve/decline + notifications | yes | yes, guests approve via OTP | yes (signed in) |
| S5-05 walk-in: shop creates request + quote for a customer | yes | yes, QR code (browser-tested) | yes, QR code and share link |
| S5-06 `Idempotency-Key` + `ETag`/`If-Match` | yes | used by every action | used by every action |
| S5-07 request → 3 quotes → approve end-to-end | backend test | Playwright (real API, DB and browser) | component tests |

## 3. Beyond the sprint
- Quote expiry sweep and in-app alerts for the shop (approved, not chosen, declined, expired); cancelling a request withdraws open quotes.
- `quotes.monthly_limit` plan capability enforced at send, in Kigali calendar months.
- Revisions: "make a new version" replaces the live quote only when sent, so a customer never loses a quote mid-decision.
- One lock per request, so approving, sending and cancelling at the same moment cannot collide (`tests/quotes/test_concurrency.py`).
- Mobile walk-in draws the QR code.
- Per-factor badges (lowest price, best parts, fastest, longest warranty, nearest, most trusted) with **no hidden overall score**.
- Staff metrics endpoint: median and p90 time to first quote, share of requests with 3+ quotes, acceptance rate.
- Guest quotes merge into the account on sign-in; request lists show quote counts.
- Customer is told in-app and by message when a quote arrives and when they approve; the chosen shop is messaged.
- ADR-0022, data-model and API-design notes.

## 4. How the exit criterion was checked
- `backend/tests/quotes/test_quote_flow.py`: a guest request reaches three shops, each sends a quote, the customer compares (badges asserted), approval needs the version they saw (428/412 checked), the other two quotes become `not_chosen`, a retry with the same key is a no-op, a second approval is refused, and **every UPDATE, DELETE and TRUNCATE against the approved quote, its lines and its snapshot fails for both the app and admin database roles**.
- Further tests: attribution written once, expiry, revision/supersede, shop-to-shop and customer privacy, walk-in with customer OTP approval, guest→account merge, plan limit, cancel withdraws, sweep, staff metrics, pure rules (attribution, badges, hashing).
- The tenant-isolation ratchet now seeds quotes, lines and snapshots and still passes.
- Migration 0007 was applied up, down and up again, and `alembic check` reports no drift.
- OpenAPI diff is additive: 14 new operations, two new optional fields (`quote_count`, `approved_quote_id`) on request schemas, no removals.

## 5. Results
| Suite | Result |
|---|---|
| Backend | **262 passed** (241 + 21 new); ruff, mypy, 17 import contracts clean |
| Web | **105 passed**, eslint and tsc clean, production build succeeds |
| Web end-to-end | **2 passed** (Playwright, Chromium at phone size, PostgreSQL 16) |
| Mobile | **70 passed**, eslint and tsc clean, Metro export succeeds |

## 6. Not verified
1. **No real provider.** Message adapters were not exercised; the three new WhatsApp templates are not approved.
2. **Kinyarwanda** is `[rw-todo]`; French copy is unreviewed.
3. The mobile app was type-checked, unit-tested and bundled, not run on a device or emulator. The QR code has not been scanned by a real camera.

## 7. Follow-up fixes (review of the first push)
- Two approvals at once could deadlock, and a revision sent during an approval failed with a server error.
- A cancel racing an approval also succeeded, overwriting the `approved` request with `cancelled`.
- `If-Match: *` let a customer approve content they had not seen.

## 7. Next (Sprint 6)
Tickets, status flow and the customer timeline build on `quote_snapshots`; replace the "prior approval" proxy for repeat customers with completed jobs.
