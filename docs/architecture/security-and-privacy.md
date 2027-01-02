# Security and privacy

Planning guide, **not legal advice**. Rwandan counsel must confirm every legal statement (long-lead item L-02).

## 1. Principles

1. **Minimum data**: collect only what a feature needs; defaults private.
2. **Consent per purpose**, versioned, revocable, recorded in `consents`.
3. **Defence in depth**: app checks + RLS + least-privilege DB roles + network segmentation + audit.
4. **Fail closed** on authorisation; **fail safe** on notifications (never leak personal data into messages beyond what the recipient needs).
5. **Security is tested**, not asserted: isolation tests, SAST/DAST, dependency scanning, restore drills.

## 2. Law No. 058/2021 mapping (verify with counsel)

| Obligation | Engineering response | Sprint |
|---|---|---|
| Register as controller/processor with NCSA | Registration filed before first real customer record | long-lead L-03 |
| Lawful basis and consent | `consents` ledger; consent screens in rw/en/fr; purposes listed in privacy notice | S1 |
| Data subject rights (access, correction, deletion, portability, objection) | `/me/data-export`, `/me/delete`, `/me` PATCH; erasure strategy keeps Passport chains valid (data-model §4) | S9, S11 |
| Storage in Rwanda unless authorised | Rwanda hosting; classification table; authorisation sought for messaging vendors (review B1) | S0, L-04 |
| Breach notification ≤48 h | Incident runbook, on-call contacts, notification template, evidence capture | S11 |
| DPO where required | Founder acts until threshold; appoint when required | L-03 |
| Children's data | Age gate in terms; no marketing to minors; device registration for minors only via guardian account | S1 |

## 3. Threat model (STRIDE summary; refine in Sprint 1 and each stage)

| Asset | Threat | Mitigation |
|---|---|---|
| Accounts (phone OTP) | SMS pumping, OTP brute-force, SIM swap, enumeration | Throttles and spend caps; 6-digit OTP with 5 attempts and 5-minute expiry; generic responses; new-device alerts; MFA for staff/admin |
| Tenant data | Cross-tenant read/write (IDOR) | Membership checks + RLS + generated isolation tests; no integer ids; deny-by-default routers |
| Passport integrity | Tampering, forged repair history, fake "verified" entries | Hash chain + platform signature; only verified shops can record verified events; owner notes visibly separate |
| Reviews/ranking | Fake reviews, review rings, paid ranking | Review only after evidenced, confirmed job; graph analysis; labelled promotion; human review before penalties |
| Payments (later) | Fraud, replay, double-spend | PSP-hosted flows, webhook signature + idempotency, ledger invariants, no card/wallet secrets stored |
| Media | Malware, EXIF GPS leak, hotlinking | Type/size validation, AV scan (ClamAV) in worker, EXIF stripped, private bucket with signed URLs |
| Secrets | Leak via repo or logs | gitleaks in CI and pre-commit; SOPS; log scrubbing tests; rotation runbook |
| Supply chain | Malicious package | Pinned lockfiles, Dependabot, `pip-audit`, `pnpm audit`, ≥14-day-old versions for new deps, Trivy on images |
| Availability | DDoS, resource exhaustion | Edge rate limits, bounded queues, request size limits, timeouts, autoscaling workers later |
| Insider | Excess admin access | Platform roles least privilege; every admin action in `audit_log`; admin MFA; quarterly access review |

## 4. Controls

**Transport/storage.** TLS 1.2+ (prefer 1.3), HSTS; Postgres encrypted volumes; backups encrypted with age keys held in two places; field-level AES-GCM for IMEI/serial (data-model §5).

**AuthN/Z.** JWT access 15 min (EdDSA/RS256 with `kid` rotation); refresh tokens opaque, hashed at rest, rotated, family revocation on reuse. Web: `httpOnly` cookie + CSRF double-submit for cookie-authenticated mutations. Mobile: SecureStore, biometric re-auth optional.

**Application.** Pydantic validation at every edge; parameterised SQL only; output encoding (React default) + CSP (nonce-based) + `frame-ancestors 'none'`; SSRF guard on any URL fetch; upload content sniffing; strict CORS allow-list; security headers via Caddy and Next.

**Logging/audit.** Structured JSON; PII scrubber middleware; `audit_log` for verification actions, role changes, data exports/deletions, admin actions, Passport transfers, plan changes.

**Privacy engineering.** Redacted public Passport view (no owner, no serial); share grants with expiry; analytics events contain pseudonymous ids only; data-export bundle generator; erasure job with legal-hold checks.

**Pipeline.** Pre-commit: gitleaks, ruff, eslint. CI: CodeQL, Semgrep, Bandit, pip-audit, pnpm audit, Trivy, license check, OpenAPI breaking-change check, Schemathesis on staging, ZAP baseline against staging weekly.

**Ops.** Least-privilege SSH (keys + bastion/Tailscale), fail2ban, unattended security updates, per-environment secrets, restore drills monthly, tabletop incident exercise before launch.

## 5. Pre-launch security gate (Sprint 11)

- External or peer penetration test on auth, tenant isolation, media upload, Passport public view.
- Zero critical/high open findings; medium have owners and dates.
- Backup restore drill passed within 30 days.
- Privacy notice and consent text reviewed in all three languages.
- NCSA registration confirmed; messaging-vendor authorisation or legal opinion on file.

## 6. Incident response (outline)

Detect → triage (severity matrix) → contain (revoke sessions/keys, disable features via flags) → assess data affected → notify NCSA within 48 h when personal data is breached → notify affected users → post-mortem within 5 working days with action items tracked in the backlog.

## Offers and follows (Sprint 29, ADR-0046)

Consent to offers is separate from repair-message opt-ins and is never inferred from following.
Shops get counts only. A stop link for offers (`/stop/m-…`) ends offers; a stop link or `STOP`
reply on any message also ends them. Data export and erasure cover follows, reports, consent and
post authorship; consent rows are revoked and kept as evidence.

## New arrivals and alerts (Sprint 30, ADR-0047)

Saved items, reminders, alert choices and alert history are private to the person. Shops see counts
rounded up to 5. Device ownership is read only for people who switched suggestions on, and is never
shown to a shop. Push about followed things is off until chosen. Export and erasure cover all of it.
