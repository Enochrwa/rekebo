# ADR 0027 — Mobile outbox, push notifications and app links (Sprint 9)

- Status: accepted · Date: 2026-12-20 · Sprint 9 · Builds on [ADR-0015](0015-api-contract-versioning.md) (idempotency keys), [ADR-0024](0024-conversations.md) (chat), [ADR-0025](0025-device-passport.md) (public passport links)

## Context
The phone is where most Rwandan customers and shop staff use Rekebo, often on a weak or expensive connection. Sprint 9 makes the app dependable there: it must not lose what a person typed, must tell them when something changes without leaking it to a lock screen, and must open the right screen from a link.

## Decisions

**Offline outbox**
1. **A repair request or a chat message made without a connection is stored on the phone (SQLite) and sent later.** Each row keeps the `Idempotency-Key` it will use, so a request that reached the server just before the connection dropped is never created twice on replay.
2. **Photos are uploaded first and remembered.** The row's payload records which photos are already uploaded, so a replay resumes instead of re-sending everything.
3. **Backoff is 5 s doubling to 30 min, 8 attempts.** A refusal by the server (a 4xx other than timeout, rate limit or "still running") is not retried: the person sees it in "Waiting to send" and can fix, retry or discard. Waiting for a connection is not a failed attempt.
4. **Only error codes are stored** (never the server's message, which could echo what the person wrote).
5. Not queued: anything that needs the latest server state to make sense (approving a quote with `If-Match`, paying, disputes). Those say "no connection" honestly.

**Photos**: longest edge 1600 px, JPEG quality 0.7, on the phone before upload (a few hundred KB instead of several MB). The server still re-encodes and strips EXIF.

**Push (S9-04)**
6. **Expo Push Service over FCM.** The app registers an Expo token with `POST /v1/me/push-tokens`; sign-out deletes it first. A token belongs to whoever holds the phone now: registering it again moves it, so a resold or shared phone stops notifying the previous person. At most 10 live phones per person.
7. **A push is a nudge, not a message.** Title and body are generic and localised (rw/en/fr) per kind: no names, phone numbers, amounts or message text, because a lock screen is public. `data` carries only `{kind, path}`.
8. **The route is built from ids on the server and checked again in the app** against an allowlist; anything else is ignored.
9. **The person's switches still apply.** A kind's preference topic and quiet hours (default 21:00–07:00) are checked in the push handler; during quiet hours the push is held until they end. Dispute and privacy notices cannot be switched off.
10. **Fan-out is one hook.** Whenever a new in-app notification is created (deduplicated by its key), a `push.send` outbox event is enqueued with ids only. If the provider is down the event retries; `DeviceNotRegistered` revokes the token.
11. **Permission is asked after a first meaningful action**, with a reason, never on first launch. `GET /v1/meta/client-config` carries `flags.push` as a kill switch.
12. Erasing an account deletes its tokens; the data export does not include them.

**App links (S9-04)**
13. Android verified links for `rekebo.com` paths **`/p`, `/t`, `/s`, `/find`** and the `rekebo://` scheme. The website serves `/.well-known/assetlinks.json` from `ANDROID_APP_SHA256_CERT_FINGERPRINTS` (empty list when unset, never a made-up fingerprint).
14. **Bare shop slugs (`/akim`) stay on the website.** An Android intent filter matches a path prefix, and "any first segment except the reserved ones" cannot be written; matching `/` would capture the whole site. Follow-up: an "Open in the app" button on the shop page.

**Update gate**
15. The app reads `client-config` at start (cached, fails open offline). Older than `min_supported_version.mobile` → blocking "Update required" screen with the store link; a maintenance message blocks too.

## Consequences
- A push can arrive for something the person has already seen; opening the app is always the source of truth.
- The Kinyarwanda push texts are short placeholders for the copywriter to review (like `[rw-todo]` in the app strings).
- Long-lead items before real pushes work: a Firebase project and `google-services.json` (EAS file secret), the Expo project id, the Play signing fingerprint for app links. Until then development and `PUSH_ENABLED=false` use a no-op gateway: in-app notices still work, nothing is sent to phones.
