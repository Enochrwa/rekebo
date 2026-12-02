# Frontend (web) and mobile architecture

## 1. Shared principles

- **One API contract**, generated client in `packages/api-client` (OpenAPI → TypeScript types + TanStack Query hooks).
- **One design language**: tokens in `packages/design-tokens` (teal `#0F5C63`-family for trust, banana-leaf green for renewal, sun gold for value — final values set by the designer in S0; structure fixed now: colour scales, spacing 4-pt grid, radii, type scale, elevation, motion durations, light/dark).
- **One set of strings**: `packages/i18n/{rw,en,fr}/*.json`, ICU MessageFormat, keys namespaced by feature (`quotes.approve.cta`). Build fails if a key exists in one language and not the others (Kinyarwanda may fall back to `en` only on non-launch-critical screens, tracked by a report).
- **One primary action per screen**, icons plus words, 48 px targets, honest empty states, Truth Labels beside every health/price/rating.
- **Light by default**: images compressed on device; skeleton screens; no blocking spinners; list views default, maps lazy.

## 2. Web (`frontend/`, Next.js App Router)

### Route groups

```
src/app/
  (public)/                 SSR/ISR, indexable, minimal JS
    [slug]/                 Duka page  → rekebo.com/akim   (see reserved slugs)
    p/[code]/               Redacted public Passport (QR landing)
    find/                   Search + results (list default)
  (auth)/login, verify
  (app)/                    Customer web app (client-heavy, authenticated)
    devices/, requests/, quotes/, tickets/, settings/
  (dash)/dashboard/[business]/   Shop dashboard (Duka dashboard)
    requests, quotes, tickets, catalog, customers, insights, team, settings
  (admin)/admin/            Verification queue, moderation, audit (platform roles + MFA)
  api/                      Only BFF helpers (cookie refresh, health); business logic stays in backend
src/middleware.ts           host → tenant rewrite, locale negotiation, security headers/nonce
```

### Tenant URLs and reserved slugs (ADR-0009)

- Default: `rekebo.com/{slug}`. Premium: `{slug}.rekebo.com` (middleware rewrites host to the same route; canonical URL is the path form unless the business owns the subdomain as primary). Custom domains later via `business_domains`.
- **Slug rules:** 3–32 chars, `[a-z0-9-]`, no leading/trailing hyphen, no double hyphen, unique, case-insensitive, **immutable except via admin rename with permanent 301 from the old slug**.
- **Reserved list (never assignable; enforced in DB CHECK + app):** every top-level route name (`api, app, dashboard, admin, login, verify, find, p, s, help, about, terms, privacy, pricing, blog, press, careers, contact, status, static, assets, _next, well-known, robots, sitemap, favicon, manifest, sw`), locale codes (`rw, en, fr, sw`), country codes, `rekebo, www, mail, cdn, img, tiles, support, security`, and the 5,000 most-reported brand/offensive terms (list in `backend/app/modules/businesses/reserved_slugs.txt`). New top-level routes must be added to the list **before** merge.
- Locale is **not** in shop URLs: language from cookie → `Accept-Language` → business default; `?hl=` override; `hreflang` alternates emitted. Platform pages (`/find`, `/help`) may use locale prefixes `/rw/…`.

### Data fetching

Server Components fetch public data (cached, tag-revalidated by `revalidateTag` on business/catalog events). Authenticated screens use TanStack Query with the generated hooks. Mutations always send `Idempotency-Key`; failed offline mutations enter a persisted queue (IndexedDB) and replay with the same key.

### PWA

Serwist service worker: precache shell, runtime cache for recent pages/API GETs (stale-while-revalidate), background-sync queue for mutations, offline fallback page ("No connection — your actions are saved"). Web manifest with icons, `display: standalone`. Install prompt only after first successful action.

### Performance budgets (CI-enforced)

Public page: ≤150 KB total transfer where possible, ≤100 KB gzipped JS, LCP ≤2.5 s on throttled 4G / Moto-G-class CPU, CLS <0.1. Images: AVIF/WebP, `srcset`, lazy; fonts: system stack first, one variable web font max with `font-display: swap`.

### Accessibility and i18n QA

axe in Playwright, keyboard paths, RTL-safe CSS logic (future-proof), pseudo-localisation build to catch hard-coded strings and overflow (Kinyarwanda strings run long).

## 3. Mobile (`mobile/`, Expo + React Native)

### Structure

```
mobile/app/                    Expo Router (file-based)
  (auth)/ login, verify
  (tabs)/ home (find a fix), requests, devices, account
  (shop)/ dashboard, requests, quotes, tickets, catalog      (visible when user has a membership)
  (agent)/ onboard, verify                                   (platform role agent)
  p/[code]  deep link to Passport view
mobile/src/features/<feature>/  screens, hooks, components, queries (mirrors web feature names)
mobile/src/ui/                 Primitives built on design tokens (Box, Text, Button, Sheet, Field, EmptyState, TruthLabel)
mobile/src/lib/                api (generated client + auth), storage, offline outbox, analytics, i18n, push
```

### Key decisions

- Android-first (target API 26+; test on 2–3 GB RAM devices); iOS builds enabled from Sprint 10 but not release-blocking.
- **New Architecture only** (current Expo SDKs dropped legacy architecture). Hermes. Keep Expo SDK within one version of latest; upgrade each SDK in a dedicated chore sprint slot (S12, S18, S24), never mid-feature. Avoid upgrading SDK and adopting new native libs in the same sprint.
- Tokens in `expo-secure-store`; refresh rotation shared with web contract.
- **Offline:** TanStack Query persisted cache (MMKV or `expo-sqlite`) + `outbox` table in `expo-sqlite` for mutations with idempotency keys; connectivity banner; photo uploads resumable in chunks.
- Push: `expo-notifications` → FCM; tokens registered via `/me/push-tokens`; WhatsApp/SMS remain the primary channels.
- Deep links / universal links: `rekebo.com/{slug}`, `rekebo.com/p/{code}` open the app when installed (Android App Links verified through `assetlinks.json` served by the web app).
- Updates: EAS Update for JS-only fixes (staged rollout); native changes ship via store with min-version enforcement from `/v1/meta/client-config`.
- Maps: MapLibre RN, list is default; location requested only on first "near me" use with rationale; district picker works with no permission.
- Camera/gallery: `expo-image-picker` with on-device compression (`expo-image-manipulator`), EXIF kept only until upload then stripped server-side.
- Testing: Jest + Testing Library; Maestro flows for sign-in, request→quote→approve, register device; release candidate tested on real low-end Android.

## 4. Shared packages contract

| Package | Exposes | Consumed by | Rule |
|---|---|---|---|
| `api-client` | Types, `createClient`, hooks | web, mobile | Generated only; never edited by hand |
| `design-tokens` | JSON + TS tokens, Tailwind v4 theme file, RN theme object | web, mobile | One source of truth; designer edits here |
| `i18n` | Catalogs + `t()` helpers + key linter | web, mobile | No literals in UI code |
| `validators` | Zod schemas for phone, slug, money, IMEI check digit, quote line | web, mobile | Mirror server constraints; server is authoritative |
| `config` | tsconfig, eslint, prettier presets | all TS | One lint standard |

## 5. Design system deliverables (Sprint 0–2)

Brand brief → designer; Figma file with tokens, 20 core components, 12 key screens (Duka page, wizard, quote compare, ticket tracker, My Devices, Passport public view, dashboard home, admin queue). Implementation: web components in `frontend/src/components/ui`, mobile primitives in `mobile/src/ui`, both reading tokens. No screen ships with ad-hoc colours or spacing.
