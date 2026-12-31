# mobile

Expo · React Native (New Architecture) · Expo Router. Android first. Scaffolded in Sprint 0 (S0-07); built out in Sprints 9–10.

See [../docs/architecture/frontend-and-mobile.md](../docs/architecture/frontend-and-mobile.md). Feature folders mirror `frontend/src/features` and backend modules.

## Sprint 9: the app on a phone

What the app does beyond Sprint 8 (the screens themselves live in `src/features/*`):

| Area | Where | Notes |
| --- | --- | --- |
| Offline outbox | `src/lib/outbox*.ts`, `src/features/requests/OutboxScreen.tsx` | A repair request (and chat messages) made without a connection is saved in SQLite and replayed with the **same** `Idempotency-Key`, so a request that reached the server is never created twice. Photos are uploaded first and remembered, so a replay resumes. The person sees "Waiting to send (n)" with retry and discard. |
| Photo compression | `src/lib/media.ts` | Longest edge 1600 px, JPEG quality 0.7, before every upload. Falls back to the original if the device cannot re-encode. |
| Update / maintenance gate | `src/lib/client-config.tsx` | Reads `GET /v1/meta/client-config`. Older than `min_supported_version.mobile` shows a blocking "Update required" screen that opens `store_url`; a maintenance message blocks too. Fails open when offline. `useFlags()` exposes `push` and `outbox`. |
| Push notifications | `src/lib/push/` | Permission is asked after a first meaningful action, with a reason. The Expo push token is registered with `POST /v1/me/push-tokens` and removed on sign-out. A push says only that something changed; tapping it opens `data.path`, checked against an allowlist (`push/paths.ts`). |
| Deep links | `src/lib/deeplink.ts`, `app/+native-intent.ts`, `app.json` | `rekebo://…` and `https://rekebo.com` paths `/p/{code}`, `/t/{code}`, `/s/{token}`, `/find` open in the app. |
| Shop team endorsements | `src/features/shop/TeamScreen.tsx` | Owners and managers vouch for people on their team by Technician Passport code. |

### Why a shop link like `rekebo.com/akim` opens the website

An Android intent filter can match a path *prefix*, not "any first segment except the reserved ones". Matching every path would take over the whole website, so shop pages stay on the web for now. (Follow-up: an "Open in the app" button on the shop page that uses the `rekebo://s/{slug}` link.)

### Verified links (Android App Links)

1. Build once and get the signing certificate's SHA-256 (`eas credentials`, or Play Console → App integrity for the Play-signed key).
2. Set `ANDROID_APP_SHA256_CERT_FINGERPRINTS` (comma separated) in the **web** deployment. The site then serves `https://rekebo.com/.well-known/assetlinks.json`. Until it is set the file is an empty list, never a made-up fingerprint.
3. Check it: `adb shell pm get-app-links com.rekebo.app` should say `verified` for rekebo.com.

### Builds (EAS)

`eas.json` has `development` and `preview` (APK, installable) and `production` (AAB, auto-incrementing version code). The `mobile-build` workflow runs them (manually or on a `mobile-v*` tag). It needs:

| Secret / variable | What it is |
| --- | --- |
| `EXPO_TOKEN` (GitHub secret) | An Expo access token for the project. |
| `EAS_PROJECT_ID` (EAS variable) | The Expo project id; read by `app.config.js` for push tokens. |
| `GOOGLE_SERVICES_JSON` (EAS **file** secret) | Firebase `google-services.json`, needed by Android push (FCM). |
| `EXPO_PUBLIC_API_URL` (EAS variable) | The API base URL for that profile. A `production` build fails without an `https` one. |
| `EXPO_PUBLIC_WEB_URL` (EAS variable) | The website, for shared links. Defaults to `https://rekebo.com`. |

Optionally set `EXPO_ACCESS_TOKEN` on the API so the Expo push service is called with an authenticated token.

### Smoke flows (Maestro)

`.maestro/` has four short flows: sign in, register-device form, deep links, and the waiting-to-send list. Install a development or preview APK on an emulator, point it at a local API with `OTP_CHANNEL=console`, and run:

```bash
maestro test mobile/.maestro -e MAESTRO_OTP=<code printed by the API> -e PHONE=<your test number>
```

They are manual on purpose: they need a device and a running API, so they do not gate pull requests.
