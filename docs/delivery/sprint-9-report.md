# Sprint 9 report — Mobile app I: offline, push, links, builds (backend + web + mobile)

- Branch: `feat/S9-mobile-app-1` · Date: 2026-12-20 · Base: `main` with Sprint 8 merged (PR #32)
- Goal: *make the phone app dependable on a weak connection, tell people when something changes, and open the right screen from a link.*
- Design: [ADR-0027](../adr/0027-mobile-offline-push-deeplinks.md)

## Sprint 8 check before starting
All 317 backend tests passed on a clean checkout. Checked every Sprint 8 route against web and mobile. Disputes, summaries, data rights, technician profile and public passport were wired. **Four gaps found and closed in this sprint:**
1. Shop team endorsements (`/businesses/{id}/technicians`) had no screen on web or mobile → added both.
2. `/admin/metrics/gate` (and pilot/quotes metrics) had no dashboard → web `/admin/gate`.
3. The warranty card could not be opened from mobile → buttons on the customer and shop repair screens.
4. The mobile app never read `client-config` (minimum version, maintenance) → added the update/maintenance gate.

## Delivered
| Item | What |
|---|---|
| S9-01 | Gate polish: `client-config` read at start (cached, fails open), blocking "Update required" with the store link, maintenance screen, `useFlags()`. |
| S9-02 | Photos compressed on the phone (1600 px, JPEG 0.7). **Offline outbox** (SQLite): a request or chat message made offline is saved and replayed with the same `Idempotency-Key`; photos resume; "Waiting to send (n)" list with retry/discard; connectivity banner. |
| S9-03 | Quote compare/approve and ticket tracking audited; warranty card opened from customer and shop repair screens. |
| S9-04 | **Push**: `/v1/me/push-tokens` (register, list, delete), Expo delivery, fan-out from every in-app notification, generic localised text with a checked in-app route, topic switches and quiet hours respected, dead tokens revoked, erasure removes tokens. App: permission after a first action, registration, tap-to-open with an allowlist, sign-out removes the token. **App Links**: verified links for `/p`, `/t`, `/s`, `/find` + `rekebo://`; new read-only screens for a Device Passport, a Technician Passport and a share link; web serves `/.well-known/assetlinks.json`. |
| S9-05 | `eas.json` (development / preview APK, production AAB), `mobile-build` workflow (manual or `mobile-v*` tag, needs `EXPO_TOKEN`), mobile CI now also checks the generated API client, four Maestro flows in `mobile/.maestro/`. |

## Beyond the sprint
- Web: `/admin/gate` dashboard, shop team endorsements panel, "Phones that get alerts" in notification settings (list and remove), Android "Get the app" prompt (hidden unless `NEXT_PUBLIC_PLAY_STORE_URL` is set; never on public pages).
- Backend: `client-config` now returns `flags {push, outbox}` and `store_url`; row-level security on `push_tokens`; a token moves to the person holding the phone.
- Mobile: shop team endorsements screen; `app.config.js` takes FCM credentials and the Expo project id from the environment so a plain `expo start` still works.

## Verification
- Backend: 331 tests (was 317): 14 new for push (register/idempotent/limit/move between people, delete, row-level isolation, fan-out with generic text and correct route, topic off, quiet hours hold, dead token, provider outage retry, erasure), ruff, mypy, import-linter clean.
- Web: typecheck, lint, tests (new tests for endorsements, gate, assetlinks, phones panel, get-the-app). i18n parity holds.
- Mobile: typecheck, lint, 116 tests (was 90): outbox (queue, offline wait, same key on retry, backoff, give-up, photo resume, restart recovery, ordering), version gate, deep links, push route allowlist, team codes, photo compression. Metro export succeeds.

## Not done / needs you
- **Not run:** an installed build on a device or emulator; the Maestro flows were written but not executed; push through real FCM was not tested.
- **Long-lead items before real pushes work:** Firebase project + `google-services.json` as EAS file secret `GOOGLE_SERVICES_JSON`, `EAS_PROJECT_ID`, `EXPO_TOKEN` GitHub secret, Play app-signing fingerprint in `ANDROID_APP_SHA256_CERT_FINGERPRINTS` (web). See `mobile/README.md`.
- Kinyarwanda strings are `[rw-todo]` in the app, and the push texts in `backend/app/modules/push/service/copy.py` need a native copywriter's review.
- Bare shop slug links (`rekebo.com/{slug}`) still open the website (explained in ADR-0027).
- Quote approval and disputes are not queued offline on purpose (they depend on current server state).
