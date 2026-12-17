# ADR 0024 — Conversations between a customer and a shop

- Status: accepted · Date: 2026-12-17 · Sprint 6B

## Context
A customer and a shop need to talk about a request, quote or repair without handing each other their phone numbers, and both must be able to answer from the app, WhatsApp or SMS.

## Decisions
1. **One thread per request and shop.** It covers the quote and the repair ticket that follow; there is no separate per-ticket thread. This keeps one history and one place to reply.
2. **Who may write is computed, not stored.** A shop that declined or was not chosen cannot write; a cancelled or expired request closes the thread; after a repair ends it stays open for the warranty plus 30 days.
3. **A tracking link is not enough.** Reading or writing needs a signed-in account or a phone-verified guest session, because links get forwarded.
4. **Never guess a WhatsApp or SMS reply.** The thread comes from the quoted message, else a `#CODE` typed by the sender, else the only thread recently written to that number. With two candidates we ask. The number must still belong to that side. Each provider message is handled once.
5. **Words stay in the thread.** Outbox events, notification logs, templates and application logs carry ids only, and SQL parameters are hidden from error output. `whatsapp_relay_message_text` (send the words inside the 24-hour window) is **off** until the privacy review (L-04).
6. **Safety.** Either side can block or report. Staff can read a thread only while a report on it is open, and every view is audited. Rate limits apply per thread and per day, and a customer cannot send more than 10 unanswered messages.
7. **Retention.** Text and photos of idle threads are erased after `message_retention_days` (default 730; to be confirmed by counsel).
8. **Additive API.** Message reports (`/v1/admin/message-reports`) and chat photos (`/v1/conversations/photos`) have their own endpoints, so no existing response gained a new enum value (ADR-0015).
9. **Polling, not websockets.** Open threads poll every 5 s, lists every 30 s.

## Consequences
New `conversations` module behind the import contracts, with forced RLS on its tables. New templates need Meta approval (L-05) and two-way SMS needs a short code (L-18). The SMS inbound webhook is protected only by a shared secret in the URL, because the aggregator does not sign requests; access logs must not record that query string.
