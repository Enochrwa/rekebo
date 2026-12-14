# Sprint 5 — things that need your attention

Everything below needs a person, an account, a decision or a real device. None of it blocks merging the
branch; the first group should be done **before any pilot shop sends a real quote**.

## A. Do first
1. **Rotate the GitHub token you pasted in chat.** It was used only to push `feat/S5-honest-quote`; it
   was not written into the repository, git config or any file. Anything pasted into a conversation
   should be treated as exposed: revoke it under GitHub → Settings → Developer settings and issue a new one.
2. **Approve three WhatsApp templates in Meta Business Manager** (names, variables and copy are in
   `backend/app/core/message_templates.py`; category *Utility*, languages en and fr; add rw once translated):

   | Template name | Variables | English copy |
   |---|---|---|
   | `rekebo_quote_received` | shop, amount, link, stop_link | "{shop} sent you a quote: RWF {amount}. Compare and approve: {link} Stop: {stop_link}" |
   | `rekebo_quote_approved_shop` | item, link, stop_link | "A customer approved your quote for {item}. Open it: {link} Stop: {stop_link}" |
   | `rekebo_quote_approved_customer` | shop, amount, link, stop_link | "You approved {shop}'s quote of RWF {amount}. Keep this link: {link} Stop: {stop_link}" |

   Until approved, WhatsApp sends fail and fall back to SMS (Africa's Talking) when a number is opted in
   for SMS. In-app alerts work regardless.
3. **Real-provider test.** As in Sprint 4, no message has left the system through a real provider.
   Run one request → quote → approve with Meta's test number and the Africa's Talking sandbox.
4. **Deploy order.** Run migration `0007` with the migrator role, then deploy **workers before the API**.
   A worker without the new handlers would dead-letter `quote.*` events (they are replayable from the
   admin dead-letter API, so nothing is lost, but it creates noise).

## B. Decisions for you (defaults I chose are in brackets)
1. **Commission attribution** (ADR-0022): 30-day window from request to approval; a customer who approved
   the same shop in the previous 12 months, or a walk-in, is shop-owned (0%). "Prior approval" is a
   stand-in for "completed job" until tickets exist in Sprint 6. Confirm with whoever owns pricing.
2. **Part-quality vocabulary** shown to customers: genuine, OEM/equivalent, aftermarket good,
   aftermarket basic, refurbished, used. The shop *declares* it. Confirm the words and what each must
   mean legally; Truth Labels (S12) will add who vouches for it.
3. **Limits**: total up to RWF 50,000,000; 12 lines; warranty up to 730 days; validity 1–14 days
   (default 3); work time 1–720 h; plan limit 50 quotes/month on `pilot`, 3 on `free`; 40 walk-ins per
   shop per day (`WALK_IN_DAILY_LIMIT`).
4. **No overall score.** The compare view shows six factors and who wins each, never a ranking. If
   you want a "recommended" badge later it needs a written, defensible rule first.
5. **Walk-in consent.** Nothing is messaged to a walk-in customer; they scan a link and approve with their
   own OTP. The shop attests terms were shown; the customer's own acceptance is the OTP. If you want an
   explicit consent sentence at approval, it needs wording reviewed by a lawyer.
6. **Approved-quote receipt.** Customers get a SHA-256 of what they approved, not a document. A printable
   receipt (PDF with the hash) is a small follow-up.

## C. Content and translation
1. **Kinyarwanda.** All new strings are `[rw-todo] <English>` and the three message templates exist only
   in en/fr, so rw recipients receive English. A native speaker should translate the `quotes` block in
   `packages/i18n/src/messages/rw.json` and the templates.
2. French copy was written by me and should be read by a French speaker.

## D. Product gaps I knowingly left
1. **Playwright end-to-end spec (S5-07).** The repository has no Playwright setup and a browser could not
   be installed in my environment (the download host is blocked). The same journey, request → three
   quotes → approve → immutability, is an automated backend test
   (`backend/tests/quotes/test_quote_flow.py`) and the web/mobile screens have component tests. A
   browser run should be added in CI.
2. **Mobile walk-in** shows and shares the link; it does not draw a QR code (a native QR dependency is
   a build decision for you). The web walk-in screen draws the QR.
3. **Mobile guest approval.** The app requires sign-in, so guests approve on the web through the
   tracking link.
4. **Customer decline reasons**, quote chat, price-change requests and PDF receipts are not built.
5. **Admin screen** for quote metrics: the API exists (`GET /v1/admin/metrics/quotes`), there is no UI.

## E. Housekeeping
1. New web dependency: `qrcode` (MIT) and `@types/qrcode`. Approve or replace.
2. The backend test database is **not wiped between runs**. A Sprint 4 test
   (`test_guest_request_reaches_three_shops_within_a_minute`) fails on a reused database because older shops
   take the five fan-out slots; CI uses a fresh database so it is unaffected. Recreate the test DB
   (`infra/scripts/db-setup-test.sh` after dropping it) when running the suite repeatedly.
3. The tracking-link log redaction from Sprint 4 still has to be configured on your reverse proxy.
