# Penetration-test preparation and internal security review (S11-01)

This is **not** the independent penetration test. That is a human task ([H-16](human-tasks.md)). This document is (1) what the team tested and fixed itself, and (2) the brief for the outside testers.

## 1. How the internal review was done
- Read every route's access rule against the OpenAPI document. An **automated attack-surface sweep** (`backend/tests/security/test_surface.py`) calls every operation with no credentials and fails unless the route is on a reviewed public list with a reason; it also checks that an ordinary signed-in user gets 403 on every `/v1/admin/` operation. A new route that forgets its auth dependency now fails CI.
- Existing generated **tenant-isolation tests** and the RLS schema guard (every table is either tenant-scoped with forced RLS or on a reviewed exempt list) were re-run; the two new tables are on the list with their reason.
- Reviewed response headers, request limits, error reporting, log scrubbing and the container image.
- Dependency audit: `pip-audit` reports no known vulnerabilities. `pnpm audit --prod` reports 4 moderate advisories (minimatch, glob) reachable only through mobile build and test tooling (`expo` fingerprint, `jest` coverage). Nothing from them ships in the app or server. Accepted; re-check when Expo and Jest bump their dependencies.

## 2. Findings

| Id | Severity | Finding | Status |
|---|---|---|---|
| F-01 | High (availability) | The backend image started `gunicorn`, which was not a dependency: the container would not have booted in production. Found while writing the infrastructure consistency tests. | **Fixed**; test fails if the image's server is not a dependency |
| F-02 | Medium | Staff and admin sign-in used a phone code only (SIM-swap risk, listed in the threat model as "MFA for staff/admin"). | **Fixed**: authenticator-app second step with recovery codes; staff routes closed until the device verifies ([ADR-0029](../adr/0029-staff-second-step.md)) |
| F-03 | Medium | API responses carried no security headers (no-sniff, frame denial, referrer policy, CSP, HSTS). | **Fixed** (middleware + test) |
| F-04 | Medium | No request-body size limit on the API. | **Fixed**: 413 above 1 MiB (JSON); edge limit 12 MB |
| F-05 | Medium | Log and error scrubbing missed credentials inside free text: bearer headers, JWTs, refresh tokens, signed-URL signatures, otpauth links, recovery codes. | **Fixed** (scrubber + tests); error reports also drop request bodies, cookies, headers and local variables |
| F-06 | Low | OpenAPI JSON was served in production. | **Fixed**: off in production |
| F-07 | Low | Data export and account deletion needed only a session, so a stolen unlocked phone could take someone's data. | **Fixed** for anyone who turned the second step on (asked again) |
| F-08 | Low | No metrics endpoint existed; once added it must not be public. | **Fixed**: bearer token, hidden when no token is set outside dev, blocked at the edge |
| F-09 | Info | Guest-capable routes (guest requests, quote approve/decline via link, reviews, conversations, disputes by link) accept a signed-in user *or* a capability token that the service checks. The anonymous sweep can only prove they never answer 5xx, not that every token path is tight. | **Open: focus area for the external test** |
| F-10 | Info | Passkeys are not offered as a second factor. | Deferred by design (ADR-0029) |
| F-11 | Info | JS dependency advisories in build tooling (see §1). | Accepted |

Non-security defects found by the Sprint 10 audit are in the [Sprint 11 report](sprint-11-report.md).

## 3. Brief for the independent testers
**Scope**: `https://api.<domain>` (all `/v1`), the web app and public pages, the Android app (release build), the Passport and quote capability links, media upload and download, webhooks. **Out of scope**: third-party providers, denial-of-service at volume, social engineering of staff.

Please focus on:
1. **Sign-in**: OTP request/verify abuse, SMS pumping and cost, enumeration, lockouts, refresh-token reuse and theft, CSRF on cookie flows, session revocation, the second step (brute force, replay, recovery codes, lockout bypass).
2. **Tenant isolation**: cross-shop reads/writes through every object id; staff roles inside a shop; agents acting outside their shops.
3. **Capability links and guest flows** (F-09): token guessing, replay after expiry, leakage through referrer or logs, acting on someone else's request or quote.
4. **Media**: content-type confusion, polyglot files, SVG/HTML, oversized files, EXIF/location leakage, presigned URL scope and expiry, direct object access.
5. **Public Passport and shop pages**: redaction of personal data, serial/IMEI exposure, enumeration of codes.
6. **Webhooks**: signature bypass, replay, malformed bodies.
7. **Admin**: privilege escalation, role grants, the second-step reset path, audit-log completeness.
8. **Mobile app**: token storage, deep-link and app-link hijacking, outbox contents on a rooted phone, push payload contents, certificate handling.
9. **Infrastructure** (against staging that mirrors production): open ports, TLS configuration, headers, database reachability, secrets in images and logs.

Accounts for testers (a customer, two shops with staff, an agent, a moderator and an admin, all with the second step enabled) are created on staging by the team. Rules of engagement, contact and time window go in the contract.

## 4. Gate
Launch needs **zero open critical or high findings** after the external retest ([launch-checklist.md](launch-checklist.md)). Record each external finding here with an id, fix commit and retest date.
