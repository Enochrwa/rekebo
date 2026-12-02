# Risk register (engineering and delivery)

Scoring: Likelihood and Impact 1–5. Review at every sprint planning. Business risks live in the business document §13.

| ID | Risk | L | I | Trigger / early signal | Mitigation | Owner |
|---|---|---|---|---|---|---|
| R1 | Solo, part-time capacity overrun (job, graduation) | 5 | 5 | Velocity <85% two sprints | Cut ladder (sprint plan §5); second engineer by S9; protect two focus blocks/week | Founder |
| R2 | Data-residency non-compliance (messaging, CDN, tooling) | 3 | 5 | Vendor added without classification review | Data-class table; L-04; ADR-0008; PR checklist; no real data outside Rwanda | Founder + counsel |
| R3 | Cross-tenant data leak | 2 | 5 | Isolation test missing/failing | RLS + generated tests; CI blocks tables without policy; pen-test gate | Founder |
| R4 | WhatsApp template/verification delays | 4 | 4 | No Meta approval by S3 | SMS fallback; in-app notifications; start L-05 in S1 | Founder |
| R5 | SMS cost explosion / OTP pumping | 3 | 4 | Daily OTP spend alert | Throttles, caps, WhatsApp-first OTP, spend alerts | Founder |
| R6 | Rwanda hosting reliability/cost worse than planned | 3 | 4 | Staging outages, quotes high | Two providers (app/backup), IaC to move, S3/Postgres standard tech | Founder |
| R7 | Expo/React Native upgrade churn breaks builds | 3 | 3 | SDK N+2 behind | Scheduled upgrade slots S12/S18/S24; dev builds; avoid unproven native libs | Mobile lead |
| R8 | Low-end Android performance | 4 | 4 | Startup >4 s, OOM crashes on 2 GB devices | Perf budgets; low-end test device; lazy maps; PWA as fallback | Mobile lead |
| R9 | Kinyarwanda copy quality | 3 | 4 | Pilot users misunderstand screens | Native copywriter; user testing; glossary (business doc App. D) | Founder |
| R10 | PSP licensing/integration delays | 4 | 4 | No sandbox keys by S14 | Start L-08 in S6; ledger/entitlements independent; manual invoicing meanwhile | Founder |
| R11 | Passport chain bug corrupts history | 2 | 5 | Nightly verify failure | Property-based tests, verification job, append-only grants, backups | Backend lead |
| R12 | Scope creep from 18 "signature innovations" | 5 | 4 | Features added without gate | Staging rule: no stage starts before the previous gate; backlog groomed only from product requirements | Founder |
| R13 | Search quality poor for Kinyarwanda queries | 3 | 3 | Zero-result rate >15% | Synonym table curated from real queries; logging of null searches (pseudonymised) | Founder |
| R14 | Key loss (KEK/JWT/age) | 1 | 5 | — | Two secured backups; rotation runbook; restore drill includes key recovery | Founder |
| R15 | Plan assumptions invalidated by interviews (pricing, channels) | 4 | 3 | Interview scores weak | Plans/entitlements are data; channel adapters swappable; re-plan at S6 and S12 | Founder |
