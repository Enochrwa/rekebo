# Sprint 1 report — Identity I (OTP, sessions, consent) across backend, web and mobile

- Branch: `feat/S1-identity-otp-sessions-consent` · Date: 2026-12-03
- Goal (sprint plan): *a person can sign in with a phone OTP, stay signed in on web and mobile, and consent properly.*
- Status: **S1-01 … S1-04 done; S1-05 spike done as a desk study (decision needs two founder actions).** Web and mobile screens that the plan only schedules for Sprints 2/9 were built too, so the exit criterion is demonstrable end to end.

## 1. Sprint 0 audit (done first)

| Sprint 0 item | State found | Action |
|---|---|---|
| Backend skeleton, config, problem+json, request IDs, structlog scrubbing | ✅ in place, 11 tests green | — |
| Alembic baseline, PostGIS, roles (`rekebo_app` no BYPASSRLS), RLS probe test | ✅ | extended (migration 0002) |
| OpenAPI export + generated TS client + drift check | ✅ | regenerated; client extended |
| i18n package with rw/en/fr parity check | ✅ (rw strings are `[rw-todo]` placeholders by design) | added ~90 keys |
| design-tokens, validators | ✅ | added OTP validator + shared phone fixture |
| Web (Next 16) and mobile (Expo 56) shells | ✅ typecheck/test green | built the real screens |
| CI workflows | ✅ written, **never run** (no GitHub Actions in my sandbox) | path filter fixed; commit gate added |
| **Isolation-test "generator" (S0-05)** | ⚠️ only a single probe test | **closed**: `test_schema_guards.py` fails when a new table has no tenancy decision, or a `business_id` table lacks forced RLS + policy |
| **commitlint (S0-06)** | ⚠️ deferred | **closed** with a dependency-free checker (`tools/check-commit-msg.mjs`), pre-commit `commit-msg` hook and a `commits` CI job |
| `core/pagination`, `core/idempotency` from the repo-structure doc | ⚠️ missing | implemented + tested |
| Branch protection, staging deploy, Sentry | ⛔ needs your accounts (unchanged) | listed in §6 |

Verdict: Sprint 0 was fully in place except the two items above, which are now closed.

## 2. Sprint 1 scope vs delivery

| ID | Task | Result |
|---|---|---|
| S1-01 | Users, identifiers, roles | `users`, `user_identifiers` (unique per kind+value; one primary), `roles_platform`; E.164 normalisation on server (`phonenumbers`) and client, **both tested against one shared fixture file** |
| S1-02 | OTP request/verify, throttles, dev channel | 6-digit HMAC-hashed code, 5 attempts, 5 min; throttles per phone (3/10 min), per IP (10/h), per channel per day, 30 s resend cooldown; `NotificationChannel` port + console/memory adapters; `Idempotency-Key` on request; generic `202` |
| S1-03 | Sessions and tokens | EdDSA JWT with `kid` rotation; opaque rotating refresh; reuse detection with multi-tab grace; immediate revocation; web httpOnly cookie + CSRF; list/revoke devices |
| S1-04 | Consent ledger + notice versioning | versioned catalogue, append-style ledger with evidence, re-prompt on new version, API + web + mobile UIs |
| S1-05 | Spike: WhatsApp vs SMS | `docs/delivery/spikes/S1-05-otp-channel-memo.md` — **WhatsApp primary, SMS fallback**; costs, requirements, open questions |

### Beyond Sprint 1's stated scope
- **Audit log** module (planned S3-07), append-only enforced by DB grants; identity events written to it (login, register, reuse-detected, consent changes, revocations).
- **Idempotency ledger**, **cursor pagination**, **client-IP trust model** (`TRUSTED_PROXY_COUNT`), **retention purge** (`scripts/purge_expired.py`), **platform-role CLI** (`scripts/grant_platform_role.py`).
- **Web**: sign-in (phone → code → consent), account page (profile, language, privacy/consent, signed-in devices), silent session restore. *(plan: S2-06)*
- **Mobile**: same flow with SecureStore, auth-guarded navigation, account screens. *(plan: S9)*
- **Shared `AuthManager`** (single-flight refresh, transparent 401 retry, offline-tolerant restore, CSRF recovery) used by both clients.
- **ADR-0017** documenting 12 implementation decisions; API/repo docs updated.

## 3. Verification (all run in this session)

| Suite | Result |
|---|---|
| Backend pytest (Postgres 16 + PostGIS, real RLS roles) | **76 passed**, run repeatedly; ruff, ruff-format, mypy strict, import-linter (5 contracts) clean |
| Migration 0002 | up → down → up clean; `alembic check` reports no model/schema drift |
| `@rekebo/api-client` | 13 passed (incl. refresh single-flight, 401 retry, 409 retry, offline restore, web CSRF flow) |
| `@rekebo/validators` / `i18n` / `design-tokens` | 7 / 2 / 3 passed; i18n parity OK (rw awaiting copywriter: 84 keys) |
| Web (Vitest + Testing Library) | 14 passed; eslint + `tsc` clean; **`next build` succeeds** |
| Mobile (jest-expo + RN Testing Library) | 9 passed; eslint + `tsc` clean; **Metro Android bundle compiles (1,298 modules)** |
| Live end-to-end | Real TS `AuthManager` against a running uvicorn: new-user consent → rotation → app-restart restore → second device → remote revoke → B signed out → consent change → logout ✔. Web cookie path with curl: HttpOnly/SameSite/Path flags, no refresh token in body, CSRF enforced, reload recovery ✔. CORS preflight allows only the configured origin ✔ |

Notable bugs found by this process (and fixed): infinite recursion when the refresh call itself requested a token; JWT expiry using wall-clock instead of the app clock; `.ts` import extensions vs Node strip-types; reload losing the CSRF token (→ `GET /auth/csrf`).

## 4. Run it locally

```bash
# backend (needs Postgres+PostGIS: docker compose -f infra/docker/compose.dev.yml up -d)
cd backend && cp .env.example .env && uv sync && make migrate && uv run fastapi dev app/main.py
#   OTP_DEV_FIXED_CODE=123456 in .env ⇒ every sign-in code is 123456; codes also print to stderr

pnpm install
pnpm --filter frontend dev                  # http://localhost:3000/login   (NEXT_PUBLIC_API_URL)
pnpm --filter mobile start                  # Expo; EXPO_PUBLIC_API_URL (Android emulator: 10.0.2.2)
uv run python scripts/grant_platform_role.py +2507… admin   # promote after first sign-in
```

## 5. Known limitations / not verified
- **GitHub Actions have not run** (my environment cannot). All CI commands were run locally; expect to fix small environment differences on the first PR.
- **No real device/emulator run** of the mobile app and **no browser run** of the web UI (component tests + production build + live API checks only). Playwright/Maestro flows are scheduled in the plan (S5/S9).
- Cookie `Secure` flag is off only in local/test by design (`cookie_secure`); not exercised over real TLS.
- WhatsApp/SMS adapters do not exist yet (S4): staging/production cannot start with a real channel until then (guarded by settings).
- Kinyarwanda UI strings remain `[rw-todo] <English>` placeholders — the default locale will show that prefix until the copywriter delivers (L-08/§1 of the working agreements).
- No e-mail identifiers, passkeys/TOTP, account deletion/data export (Sprints 8/11).

## 6. Needs you (cannot be done from code)
1. **Rotate the GitHub PAT you pasted into the chat** — treat it as exposed. It was used only for clone/push and was removed from git config.
2. Enable **branch protection** on `main` (required checks: backend, web, mobile, commits, openapi) and open the PR from this branch.
3. **Legal minimum age** for the sign-up attestation (currently worded "minimum age … see the Terms"), and lawyer-approved Terms/Privacy text to hash into `privacy_notice_versions.text_sha256` (L-02).
4. **S1-05 actions**: start Meta business verification + templates (L-05); request 2–3 SMS aggregator quotes and start sender-ID registration once the company exists (L-01 → L-06); counsel on cross-border processing (L-04).
5. **Kinyarwanda copywriter** for the 84 `[rw-todo]` strings.
6. Generate real secrets for staging (`AUTH_HMAC_KEY_BASE64`, JWT signing key via `JWT_PRIVATE_KEY_PEM`).

## 7. Suggested next (Sprint 2 — Identity II + business onboarding)
Businesses and memberships (business roles checked per request, `set_rls_context(business_id)` on top of the user context already set), invitations by phone, public tenant URLs, business-onboarding screens. The principal dependency, RLS context hook, audit facade, idempotency helper and cursor pagination it needs already exist.
