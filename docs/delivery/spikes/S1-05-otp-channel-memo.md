# S1-05 Spike — OTP and notification channel for Rwanda: WhatsApp Cloud API vs SMS

- Date: 2026-12-03 · Status: **Recommendation, pending the two founder actions in §6**
- Question: which channel(s) carry sign-in codes and service messages at launch, and what do they cost and require?
- Method: desk research on 2026-12-03 (Meta developer docs, SMS-guideline pages of Twilio/Telnyx/Plivo/aggregators, RURA terms). **No live sends were made**, so *delivery rates are not measured* (see §5).

## 1. Recommendation (short)

1. **WhatsApp authentication templates are the primary OTP channel; SMS is the fallback.** WhatsApp is ~50× cheaper per code through international providers, supports one-tap/zero-tap autofill on our Android app, and needs no per-operator sender-ID paperwork.
2. **Keep SMS fully implemented behind the same `NotificationChannel` port** because (a) not every Rwandan phone has WhatsApp, (b) risk R4 (Meta verification delays), and (c) a WhatsApp outage must not lock users out.
3. **For SMS, prefer a local/regional aggregator with direct MTN + Airtel routes over a global CPaaS** (Twilio/Plivo list ≈ US$0.21–0.26 per SMS to Rwanda). Shortlist for quotes: Africa's Talking, Celcom Africa, Infobip. Decision needs real quotes (§6).
4. **Start both registrations now** — they are the long poles: Meta business verification + templates (L-05) and SMS sender-ID registration (L-06, ≈3 weeks, needs company registration documents, so it is blocked by L-01).
5. **Keep the code-delivery budget cap** (already built: `otp_daily_budget_per_channel`) — SMS pumping is the main financial attack on an OTP endpoint.

## 2. Cost

| | Per code to a Rwandan number | Source / confidence |
|---|---|---|
| WhatsApp **authentication** template | **US$0.0040** delivered message (Rwanda is billed at Meta's "Rest of Africa" rate; volume tiers cut it by up to 25 %) | Third-party summary of Meta's rate card effective 2026-10-01 (useinvent.com). **Secondary source — confirm in Meta's official rate card/Business Manager before budgeting.** |
| WhatsApp **utility** (quotes, appointment updates) | US$0.0040 | same |
| WhatsApp **marketing** | US$0.0225 | same |
| WhatsApp service replies (user messaged us first, 24 h window) | Free for the first 1,000 / month, then utility rate | Meta pricing page (service messages become metered from 2026-10-01) |
| SMS via Twilio | ≈ US$0.263 / segment | Twilio/aggregator pricing pages (secondary) |
| SMS via Plivo | ≈ US$0.205 (MTN ≈ 0.209, Airtel ≈ 0.238) | Plivo pricing page |
| SMS via local operator bundles / local aggregators | roughly RWF 20–30 per message (≈ US$0.014–0.02) | Single aggregator blog, **low confidence — get quotes** |

Meta charges only for **delivered** messages, per message (since 2025-07-01), by the *recipient's* country code, and revises rates at most quarterly with ≥ 1 month notice. Rates are therefore a budget line to re-check each quarter.

Rule of thumb at 10,000 sign-ins/month: WhatsApp ≈ US$40; SMS via global CPaaS ≈ US$2,000–2,600; local SMS ≈ US$140–200.

## 3. Operational requirements

### WhatsApp (Cloud API)
- OTPs **must** use an *authentication template* (Meta fixes the body text, e.g. "{{1}} is your verification code…"; only code, optional security disclaimer and expiry can vary). Sending codes as free-form text is not allowed outside the 24 h window.
- A template must carry a button: **copy code**, **one-tap autofill** (Android; needs our package name `com.rekebo.app` and app signing-hash) or **zero-tap** (Android, no button). iOS 26+ gets native keyboard autofill from the notification (from 2026-06-15). → Our Android app can offer one-tap; web uses copy code.
- Business verification, a dedicated phone number and template approval are required before any real send (L-05). Templates are per language: **we must confirm Kinyarwanda is an approvable template language** and otherwise submit rw users the English/French template (open question).
- Best practice from Meta: confirm the user's WhatsApp number before sending a code (our flow does this implicitly: the user types the number).
- Limitation: reaches only phones with WhatsApp; the user must be reachable on that number.

### SMS
- Business SMS needs an **alphanumeric sender ID pre-registered with both MTN Rwanda and Airtel Rwanda**, through the provider, ≈ 3 weeks. Documents: procuration letters (signed, stamped, **separate for MTN and Airtel**) + company registration certificate. No dynamic sender IDs; unregistered IDs are overwritten with a generic ID or not delivered (MTN).
- **Numeric/international sender IDs fail on MTN.** Use alphanumeric only.
- RURA's sender-ID terms prohibit transferring/leasing the sender ID.
- **No two-way SMS** over standard A2P routes in Rwanda → we cannot rely on "reply STOP"; opt-out must be in-app/WhatsApp.
- Promotional content generally cannot be registered on the OTP sender ID — keep OTP/transactional sender separate.
- Carrier throughput limits exist (reported ≈ 100/s MTN, 50/s Airtel) — irrelevant at our scale, relevant for bulk later.

## 4. Data residency (links to L-04, R2, ADR-0008)
Both WhatsApp (Meta) and any SMS aggregator process phone numbers and message content outside Rwanda. Phone numbers are C2 data. **Counsel must confirm the lawful basis / authorisation (Law 058/2021, cross-border transfer) before the first real message** (L-04). Mitigations already in the design: template-based messages (no free text), OTP bodies never stored (only template key + variables hash), no names or addresses in any OTP/notification text.

## 5. What this spike could *not* establish
- **Delivery rates and latency** per channel/operator in Rwanda: no trustworthy public data found. *Measure during the pilot:* log `delivered`/`failed` + time-to-delivery per channel from provider callbacks (the `notification_log` table in S4 is designed for this) and review at the S6 gate. Acceptance target proposed: ≥ 95 % delivered within 30 s on the primary channel.
- WhatsApp penetration among our target users (artisans, shop owners). Ask in the first 10 pilot interviews.
- Actual aggregator quotes and whether they support RWF billing and mobile-money top-up.

## 6. Decisions / actions needed from you
1. **Start Meta business verification and create the authentication templates (rw/en/fr)** — L-05. Confirm Kinyarwanda template availability when creating the first one.
2. **Request quotes from 2–3 aggregators** (Africa's Talking, Celcom Africa, Infobip; optionally Twilio as a global fallback) for: price per SMS to MTN/Airtel Rwanda, sender-ID registration time/fee, RWF billing, delivery-report webhook, and DLR statistics for Rwanda. Start sender-ID registration as soon as the company is registered (L-01 → L-06).
3. **Ask counsel** (L-02/L-04) whether Meta and the chosen aggregator may process Rwandan phone numbers abroad, and under what notice/consent.

## 7. How this maps to the code (Sprint 1)
- `app/core/channels.py`: `NotificationChannel` port (template key + variables; no free text). `integrations/console` adapter ships now; `integrations/whatsapp` and `integrations/sms` land in S4.
- `otp_channel` setting + per-request `channel` (`whatsapp`|`sms`) are already in the API; `otp_daily_budget_per_channel`, per-phone/IP throttles and the 30 s resend cooldown protect cost.
- Fallback logic (try WhatsApp, offer SMS after N seconds / on delivery failure) is a Sprint 4 task, designed in the port: `DeliveryResult(accepted, error_code)` already distinguishes provider failure.

## Sources (all accessed 2026-12-03)
- Meta — Pricing on the WhatsApp Business Platform; Authentication templates; Keyboard suggestions (developers.facebook.com/documentation/business-messaging/whatsapp/…)
- Rate summary for Rwanda (secondary): useinvent.com/whatsapp-pricing/rwanda
- Twilio — Rwanda SMS guidelines; Plivo — Rwanda SMS pricing; Telnyx — Rwanda SMS guidelines
- Telerivet — "Sending SMS in Rwanda: RURA registration, the two-way SMS gap, and Law 058/2021"
- sent.dm — Rwanda SMS compliance and pricing guides (secondary, aggregator marketing; treat as indicative)
- RURA licensing portal — sender-ID terms and conditions
