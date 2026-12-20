# frontend

Next.js (App Router) · React · TypeScript. Public Duka pages, customer web app (PWA), shop dashboard, admin console. Scaffolded in Sprint 0 (S0-07).

See [../docs/architecture/frontend-and-mobile.md](../docs/architecture/frontend-and-mobile.md). Route groups: `(public) (auth) (app) (dash) (admin)`. Reserved slugs: ADR-0009.

## Android App Links and the Play prompt (Sprint 9)
- `/.well-known/assetlinks.json` is served by `src/app/.well-known/assetlinks.json/route.ts` from `ANDROID_APP_SHA256_CERT_FINGERPRINTS` (comma separated, `AA:BB:…` form; malformed values are dropped). Unset gives `[]`: the app never claims links it cannot verify.
- `NEXT_PUBLIC_PLAY_STORE_URL` turns on the "Get the app" card on the signed-in home for Android phones; it is not on public pages.
