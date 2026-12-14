# ADR-0022: Honest Quote — quotes, approval snapshot, attribution

- Status: Accepted
- Date: 2026-12-14
- Builds on: ADR-0010, ADR-0014, ADR-0015, ADR-0021

## Context
Sprint 5 turns a request that reached shops into a priced, comparable commitment. The customer must see
what they are agreeing to, the shop must not be able to change it afterwards, and the platform must
record, once, whether the job came from Rekebo (PRD §5.1 commission rules).

## Decision
- **States**: `draft → sent → approved | declined | not_chosen | withdrawn | expired | superseded`.
  A sent quote's content never changes. A new price is a *revision*: a new draft (`supersedes_id`)
  that replaces the live quote only at the moment it is sent, so the customer never loses a quote
  they are about to approve. At most one draft and one sent quote per shop and request; at most one
  approved quote per request (partial unique indexes, race-proof).
- **Immutability is in the database**, not only in the service: a `BEFORE UPDATE/DELETE` trigger freezes
  every content column once a quote leaves `draft` (only status, `decided_at` and the customer
  pointer move, and only forward); a second trigger freezes lines of non-drafts. `quote_snapshots`
  has `UPDATE/DELETE/TRUNCATE` revoked from the app and admin roles **and** a trigger that refuses all
  three for every role. Tests attempt each statement with both engines.
- **Snapshot** = canonical JSON (sorted keys) of the quote, lines, shop identity, request ids,
  attribution and approval time/actor, plus its SHA-256. It holds no phone number or free text from
  the customer; the customer is the same pseudonymous `u:`/`g:` reference used by `requests`.
- **ETag / If-Match**: a draft's tag is its revision; a sent quote's tag is the first 24 hex of its
  content hash. Shop edits, send and withdraw require `If-Match` (428 if missing, 412 if stale).
  **Approve and decline also require it**, so the customer approves exactly the content they were
  shown. Every POST takes an `Idempotency-Key`; approval is additionally state-idempotent.
- **One decision per request at a time**: approve, send and cancel first take a transaction-scoped
  advisory lock keyed on the request, then re-read. Row locks alone let two approvals deadlock and let
  a cancel overwrite an approval. Customer decisions refuse `If-Match: *`.
- **Five factors, no score**: part quality (the *worst* part decides), time, warranty, distance and
  shop trust (verification tier and quotes approved in the last 12 months). The API returns the raw
  values and, per factor, which quotes win it (only when quotes differ). We deliberately publish no
  combined ranking; ranking by an opaque score would be a recommendation we cannot yet justify.
- **Attribution** is computed once at approval and stored on the snapshot: `shop_owned` when the shop
  opened the request for a walk-in customer, when the customer approved the same shop in the previous
  12 months, or when approval comes more than 30 days after the request; otherwise `platform`. The
  shop's own QR/WhatsApp link is a further shop-owned origin that arrives with direct-request links;
  until then it cannot occur. "Prior approval" stands in for "completed job" until tickets exist (S6).
- **Walk-in**: the shop opens a request and quote for a customer at its counter. Only that shop
  receives it, nothing is messaged to the customer, and they approve on their own phone through the
  tracking link and a guest OTP. This keeps consent with the customer. The customer's identity is the
  account of that phone if one exists, otherwise the guest reference, so the existing merge on sign-in
  applies to quotes too.
- **Entitlement**: `quotes.monthly_limit` (pilot 50, free 3) is checked when a quote is *sent* (drafts
  are free), counted per calendar month in Africa/Kigali.
- **Metrics**: `quotes.sent_after_seconds` makes "time to first quote" a plain aggregate;
  `GET /v1/admin/metrics/quotes` reports median/p90, share of requests with 3+ quotes and acceptance.
  Walk-ins are excluded from response-time metrics.
- **New states elsewhere**: `requests.status = approved` (not cancellable, not answerable) and
  `request_recipients.status = selected` (the chosen shop may then see the customer's number if they
  allowed it).

## Consequences
- A shop cannot quietly reprice; the audit trail is the chain of superseding quotes.
- Approval touches several tenants (other shops' quotes close), so it runs in the `system` DB role
  after the customer's own visibility of the quote was proven under RLS.
- A customer who approves a quote receives a hash, not a PDF: a printable receipt is a later feature.
- Terms acceptance for walk-in requests is attested by the shop at creation and is re-captured at the
  customer's OTP; a dedicated consent text at approval needs legal wording (see the attention list).
