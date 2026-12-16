# Pilot kit (S6-07)

## Onboarding script (10 minutes, in the shop)
Say it in the shop owner's language; the same steps apply in Kinyarwanda, French and English.
1. Sign in with the owner's phone number (OTP). Confirm the shop name and district.
2. Add or confirm 5 catalogue items with real prices (screen, battery, charging port).
3. Scan the QR kit sticker to link it to the shop; stick it where customers see it.
4. Turn on "accepting requests" and show the inbox.
5. Do a practice repair: walk-in request → quote → customer approves → move to Received → take a photo → Ready → hand over.
6. Explain: customers confirm they got the phone back; only then can they review; reviews are public and the shop can answer once.

## QR kits
Generate kits in the admin area, print stickers, hand them out with the code written on the back. A kit belongs to one shop; void lost kits.

## Baseline events
Run `infra/scripts/pilot-baseline.sql` before the pilot starts and again at the end; `GET /v1/admin/metrics/pilot` gives live counts (requests, quotes, approvals, repairs, reviews). Compare first-quote time and approval rate.

## Go-live checklist
- [ ] `infra/loadtest/k6-smoke.js` passes on staging (see its README for thresholds)
- [ ] `infra/backup/backup.sh` has produced a dump on both providers, and `restore-check.sh` restored one
- [ ] Message templates approved for the channels in use
- [ ] Accountant has confirmed receipt rules, or the card keeps the "job summary" label
- [ ] One real repair completed with evidence photos and a review
