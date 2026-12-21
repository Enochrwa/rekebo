# ADR 0028 — Shop mode, resumable uploads and conflict handling on the phone (Sprint 10)

- Status: accepted · Date: 2026-12-21 · Follows [ADR-0027](0027-mobile-offline-push-deeplinks.md)

## Context
Shops run their day from a phone on a weak connection, often with two or three people on the same shop. Sprint 9 gave the phone an outbox and push, but its audit found the pieces were not all connected (push provider, offline chat, outbox entry points). Sprint 10 makes shop work dependable on the phone: one cheap call for "what needs doing", uploads that survive a dropped connection, and honest handling when two people change the same thing.

## Decisions
1. **One call for shop mode.** `GET /v1/me/shop-mode` returns every shop the person works in (max 10) with the same counts as the web dashboard (`build_dashboard`, now shared) and a `needs_attention` figure (new requests + overdue + ready for collection + unread messages). The tab badge and the shop cards read this one response. Shops that are not active get no counts. Row-level security stays on: the context is set per shop while counting and reset to the person afterwards.
2. **Resumable uploads without chunking.** Photos are compressed to a few hundred KB, so resuming means "do not start a second asset", not "continue at byte N". `POST /v1/media/{id}/upload-target` re-signs a pending upload for its owner (404 if not theirs, 409 once finished, 410 once expired). The app remembers the asset id right after `create`; on replay it tries `complete` first (the bytes may have arrived), then re-signs and re-sends, and only creates a new asset when the server no longer has the old one (also the path against an older server without the endpoint).
3. **Conflicts are shown, not hidden.** The server already answers 412 with the current ETag. The app now says what happened: ticket and quote-list screens offer "Load the latest"; the quote builder, where the person has typed, offers "Save my version" (take the new version tag, keep the edits) or "Load the latest" (lose the edits). Nothing is overwritten silently.
4. **Flags and gentle updates.** `client-config` adds `flags.shop_mode`, `flags.resumable_uploads` and `latest_version.mobile`. A newer store build shows a dismissible nudge; only `min_supported_version` blocks.
5. **Low-end phones.** Push registration and opening the outbox database wait for the first paint (`afterFirstPaint`); the notification handler is set when the provider mounts, not at import. Android builds use R8 minify, resource shrinking and arm64 + armeabi-v7a only (`expo-build-properties`). CI fails when the Android JS bundle passes 4,800 KB (`pnpm --filter mobile bundle:budget`; today about 4,250 KB).
6. **Play release.** `mobile-submit` workflow sends a production build to the internal track; the listing lives in `mobile/store/<locale>/` and `store:check` enforces Google's length limits before submit.

## Consequences
- Staff roles that are not owner/manager can use the cards; the catalogue button stays owner/manager only (the server enforces it either way).
- The Kinyarwanda listing is a clearly marked placeholder until a native copywriter supplies the text (same rule as the app strings: `[rw-todo]`).
- Real chunked/multipart upload is left for when videos or large documents need it.
