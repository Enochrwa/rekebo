# ADR-0021: Notifications, outbox workers, guest requests and fan-out

- Status: Accepted
- Date: 2026-12-13
- Builds on: ADR-0006, ADR-0014, ADR-0017, ADR-0020

## Context
Sprint 4 sends the first proactive messages and accepts requests from people without accounts.

## Decision
- **Outbox**: retries (10 s, 60 s, 5 min, 30 min) and dead letters live in our tables, not in Dramatiq. A claim is a lease, so a lost queue message is re-claimed. `JOBS_BACKEND=inline` runs without Redis.
- **Payloads** carry ids, codes and counts. Phone numbers are resolved at send time; logs keep a keyed phone hash and a variables hash, never a body.
- **Templates are code** (`core/message_templates.py`), not the `templates` table sketched in the data model: they must change in step with Meta's approval and are reviewed in PRs.
- **Consent**: nothing proactive without an active row in `notification_opt_ins` for that phone and channel. Checkboxes are never pre-ticked. Every message has a signed, login-free stop link; a `STOP`/`HAGARIKA` WhatsApp reply also works.
- **Quiet hours** default to 21:00–07:00 Africa/Kigali; messages are held, in-app alerts are immediate. OTP is unaffected.
- **Guests** verify a phone by OTP and get a one-hour token; no account is created. Their requests merge into the account that later signs in with the same number.
- **RLS**: `requests` has no tenant column; it is forced-RLS on `customer_ref` (`u:<id>` or `g:<HMAC>`) plus a read policy for shops that received it. Workers use a transaction-local `system` role that no token can carry. Recipient policies never read `requests`, which would recurse.
- **Fan-out**: active, accepting shops in the category, same district or within 15 km; widened to the province when short. Nearer and better-verified first, then fewest requests today. At most 5 (`REQUEST_FANOUT_SIZE`).
- **Customer number**: a shop sees it only if the customer allowed it AND the shop answered "I can help" AND the request is still open.

## Consequences
- Delivery is at-least-once. A crash between a provider accepting a message and our commit can send it twice.
- The provider call runs inside the event's transaction. Fine at pilot volume; revisit with throughput.
- Tracking and stop links are bearer capabilities. The API redacts tracking tokens from its request log; reverse-proxy and web-server access logs must do the same before launch.
