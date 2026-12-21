# Sprint 10 report — Mobile app II: shop mode, offline robustness, Play internal track (backend + web + mobile)

- Branch: `feat/S10-mobile-shop-mode` · Date: 2026-12-21 · Base: `main` with Sprint 9 merged (PR #33)
- Goal: *shops can run their day from a phone on a weak connection, and the app can reach testers through Google Play.*
- Design: [ADR-0028](../adr/0028-mobile-shop-mode-resumable-uploads-conflicts.md) · Release steps: [play-release.md](play-release.md)

## Sprint 9 check before starting
Read the Sprint 9 report and audited it against the code. The backend half was in place (push module, client-config, app-link routes). **The mobile half was written but not connected. Three gaps found and closed first:**
1. `PushProvider`, the permission card, the account switch and `unregisterPush` were never mounted or called, so no phone registered a token, alert taps did nothing and sign-out left the token behind → mounted at the root, card shown after a first request, switch added to Account, token removed before sign-out.
2. The outbox had a chat handler but the thread screen never queued anything → offline messages now go to the outbox with their own key and show as "waiting" in the thread.
3. The "Waiting to send" list could only be opened from the request form → links on Home and Account.
Regression tests read the sources so these cannot silently come undone.

## Delivered
| Item | What |
|---|---|
| S10-01 | My Devices, Passport view and register device already existed from Sprints 7 and 9; verified, now reachable from Account. |
| S10-02 | **Shop mode**: `GET /v1/me/shop-mode` (all my shops + counts in one call), shop cards with inbox / repairs / quotes / messages / walk-in / summary shortcuts and counts, "needs attention" badge on the My shops tab, polling every minute, `flags.shop_mode` kill switch. Inbox, quote builder and ticket transitions already existed and are reached from the cards. |
| S10-03 | **Resumable uploads**: `POST /v1/media/{id}/upload-target`; the app remembers the pending asset and finishes it after a restart instead of creating another. **Conflict UX**: a clear message with "Load the latest" on ticket, quote and decision screens; the quote builder lets you keep your edits or take theirs. Offline chat (above). |
| S10-04 | Push registration and the outbox database open after first paint; notification handler set on mount; R8 minify + resource shrinking + arm64/armeabi-v7a only; bundle budget script and CI step (budget 4,800 KB, current about 4,250 KB). |
| S10-05 | `mobile-submit` workflow (internal track), listing in `mobile/store/{en-US,rw-RW,fr-FR}` with a length checker, Play release guide. The Kinyarwanda listing is a marked placeholder. |
| S10-R | Used for the Sprint 9 repairs above. |

## Beyond the sprint
- `client-config` now has `latest_version.mobile` and the app shows a dismissible "update available" nudge (blocking stays on `min_supported_version`).
- Web: "Run your shop from your phone" prompt on the shop page for Android phones (hidden without the store URL).
- Maestro flow for shop mode; ADR and release guide.

## Checks
- Backend: 335 tests pass (4 new in `tests/mobile`: shop mode lists only my shops, upload resume/owner-only/expiry, client-config flags); ruff, mypy and import-linter clean; OpenAPI and the generated client regenerated and checked.
- Mobile: typecheck and lint clean, 130 tests pass (14 new); Android bundle exports.
- Web: typecheck and lint clean, 153 tests pass; i18n parity check passes.

## Not done / needs a person
- Not run on a real device or emulator: Maestro flows, push on a physical phone, the EAS build and the Play submit (need `EXPO_TOKEN`, Play service-account key and a Play Console app).
- The Kinyarwanda strings for the new screens and the Play listing are `[rw-todo]` placeholders awaiting a native copywriter.
- Long lists on mobile still use scroll views; paging them with virtualised lists is the next performance step if the pilot shows slow screens.
- Shop mode counts come from the existing dashboard definitions; no new per-shop settings.
