# Review of the business document (v1.0) and decisions taken

The business document is strong on product intent. Building from it exposed items that are contradictory, under-specified, or legally sensitive. Each is listed with the **decision this plan takes**, so engineering is not blocked. Change any decision by editing this file and the linked ADR.

## A. Contradictions inside the document

| # | Finding | Where | Decision taken |
|---|---|---|---|
| A1 | **Stage numbers in the revenue table do not match the build stages.** Revenue table: supplier plans = Stage 4, inspections/premium = Stage 5, Fleet = Stage 6. Build stages: Stage 4 = Intelligence v1, 5 = Commerce & Parts, 6 = Payments & Hold, 7 = Fleet & Cheki. | §9.1 vs §14.1 | Build stages (§14.1) win. Reconciled map in `01-product-requirements.md` §4: premium → Stage 4, supplier plans & referrals → Stage 5, commission → Stage 6, Fleet & Cheki inspections → Stage 7. |
| A2 | **The financial model assumes payments from Year 2, but payments are Stage 6, after Parts and Marketplace.** Year-2 commission (RWF 9 M) and Year-2 inspections (RWF 1.5 M) are earlier than the build order allows. | §9.5 vs §14.1 | Payments PSP onboarding starts in Sprint 6 (long lead). Payments build is pulled to Stage 5b (Sprints 16–18), ahead of Second-Life. Inspections revenue moves to Year 3 in a re-run of the model (owner: founder). |
| A3 | **90-day plan builds the MVP in weeks 5–8 (4 weeks)** including requests, quotes, tickets, manual Passport with QR, admin verification, field-agent tool, three languages and WhatsApp. §9.7 itself names founder time as the top risk. | §16 vs Appendix C | Honest re-plan: Pilot beta (30 shops live) lands end of **Sprint 6 (≈14 weeks from start)**, not week 10. Scope cuts are listed in sprint plan §2. The 90-day "learn and prove" phase starts when the pilot starts. |
| A4 | **Web-first vs "web + mobile app".** The document says PWA first, React Native later. The request is now for both from the start. | §8.1 vs repo brief | Folder structure and shared packages exist from day one; **web ships first (shops live on it), Expo Android beta ships Sprint 10**. No code duplication: generated API client, shared tokens, shared i18n. |
| A5 | "Passport events carry a **signature from the recording shop**" but shops have no keys, and the Truth Label **Measured** needs a companion agent that is Phase 3. | §11.1, §6.2 | MVP events are **server-signed on behalf of the tenant** (per-tenant Ed25519 key held server-side) and say so. Real shop-held keys are a later upgrade because the event schema carries `signer_type` from day one. No Measured labels until the companion agent exists. |
| A6 | **Append-only hash-chained events vs right to erasure.** Law 058/2021 gives deletion rights, but a chain cannot be edited. | §11.1 vs §12.3 | Events contain **no direct personal data** (pseudonymous ids only). Personal data lives in mutable tables and is deleted or anonymised; chains stay valid. See ADR-0011. |

## B. Legal and data-residency issues the document does not resolve

| # | Issue | Why it matters | Decision / action |
|---|---|---|---|
| B1 | **WhatsApp Business Platform (Meta), SMS aggregators, Cloudflare CDN/R2, error tracking and any LLM API all process personal data outside Rwanda.** The document insists personal data stays in Rwanda unless authorised. | Messaging is the core channel; it cannot be skipped. | Data classification (A5 doc) decides what may leave: phone numbers and message text to WhatsApp/SMS are processed abroad by necessity → **seek NCSA authorisation / legal opinion before real traffic** (long-lead item L-04). Public Duka content (no personal data) may use CDN/R2. Photos with personal content stay in Rwanda storage. No real personal data to LLMs; de-identify first. |
| B2 | **Proxying authenticated API traffic through a foreign CDN** is itself cross-border processing. | Cloudflare proxy sees request bodies. | Public, cacheable, personal-data-free pages go through CDN. The authenticated API origin is **not** proxied until counsel signs off (ADR-0008). |
| B3 | **IMEI/stolen-device checks** need police/RURA agreements and legal review. | Document says "do not launch without". | Feature stays behind a flag; only IMEI **capture** (encrypted) ships with the Passport. Public check is Stage 8+. |
| B4 | **Rekebo Hold** needs a licensed partner; **commission on shop's own customers = 0%** needs attribution rules. | Disputes about "who brought the customer". | Attribution rules are specified in `01-product-requirements.md` (§5) before billing code. Funds never held by Rekebo (ADR-0013). |
| B5 | **Receipts**: Rekebo-generated receipts must interact with RRA e-receipt (EBM) obligations. | Could make a "receipt" legally misleading. | Rekebo documents are named **"job summary / warranty card"** until an accountant confirms; "receipt" label is a one-line config change. |

## C. Under-specified for engineering (filled in by this plan)

| # | Gap | Resolution |
|---|---|---|
| C1 | URL namespace: `rekebo.com/akim` collides with platform routes and locale prefixes. | Reserved-slug list fixed now (ADR-0009). Locale never in shop URLs. |
| C2 | Customer without account asks for quotes ("no account to browse or ask"). | Guest requests identified by verified phone (OTP at the moment of value) → account is created lazily and merged on sign-up. |
| C3 | Data model keyed on `tenant_id` but institutions (Fleet) are customers, not tenants. | `businesses` (provider side) and `organizations` (institution side) are separate; device ownership is polymorphic and time-ranged. |
| C4 | Multi-country expansion (Year 4) is not in the data model. | `country_code`, currency, locale, admin-area hierarchy are generic from day one. |
| C5 | Subscription gating by plan name would hard-code pricing. | Entitlements are capability flags; plans are data (ADR-0013 appendix). |
| C6 | Money: RWF has no minor unit; future UGX/KES/TZS too. | BIGINT whole units + ISO currency code; no floats (ADR-0010). |
| C7 | Mobile apps cannot be force-updated instantly. | Minimum-supported-version endpoint, additive-only API, feature flags (ADR-0015). |
| C8 | Free object storage is small (R2 free = 10 GB). | Storage tiering and image budgets (`tech-stack.md` §5). Upgrade path is a config change thanks to the S3 abstraction. |

## D. Items to validate with real users before they become code

- Willingness to pay for Growth/Pro/Plus (interviews, Appendix A of the business doc).
- Whether shops will install the PWA or prefer WhatsApp-only flows (decides how much to invest in the dashboard vs the bot in Sprints 4–6).
- Whether customers accept OTP at the moment of requesting quotes.
- Kinyarwanda copy for every screen — hire a native copywriter in Sprint 2 (long-lead L-09).
