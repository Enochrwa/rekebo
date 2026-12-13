# Sprint 4 report — Notifications and requests (backend + web + mobile)

- Branch: `feat/S4-notifications-requests` · Date: 2026-12-13 · Base: Sprint 3 merged
- Goal: *a guest in a pilot district describes a cracked screen; three shops are notified within a minute.*

## 1. Sprint 3 check (done first)
Re-run on a clean checkout: 219 backend, 89 web and 63 mobile tests, ruff, mypy, import contracts and typecheck all passed.

## 2. Delivered
| Item | Backend | Web | Mobile |
|---|---|---|---|
| S4-01 templates, preferences, log, WhatsApp + SMS adapters | yes | settings | settings |
| S4-02 outbox, Dramatiq workers, dead letters | yes | – | – |
| S4-03 requests API, guest token, OTP at send, merge | yes | guest + signed in | signed in only (the app requires sign-in) |
| S4-04 eligibility and fan-out; WhatsApp/SMS + in-app | yes | alerts | alerts |
| S4-05 request form (photo, fault chips, district), shop inbox | yes | yes | yes |
| S4-06 opt-in records, quiet hours, one-tap stop | yes | yes | preferences (quiet-hour times are web only) |

## 3. Beyond the sprint
Tracking link for guests; shop "I can help / Not for us" with consented phone reveal; customer told when a shop can help; cancel; pause incoming requests; WhatsApp→SMS fallback for messages and OTP; signed provider webhooks and delivery statuses; dead-letter replay and delivery statistics (admin API, no screen); request expiry and 12-month guest anonymisation; daily request limit; tracking-token log redaction.

## 4. How the exit criterion was checked
- Automated test: guest request → 3 seeded shops notified, using test channels.
- Live run with uvicorn, Redis and a Dramatiq worker (console channel).
- Chromium against the production web build: guest submit → shop owner alert → "I can help" → number shown → customer view updated.

## 5. Not verified — do these before a pilot
1. **No message has left the system through a real provider.** The adapters are tested against mocked HTTP. Run them with Meta's test number and the Africa's Talking sandbox.
2. **WhatsApp templates are not approved.** Create the names in `core/message_templates.py` in Business Manager.
3. **No Kinyarwanda.** New UI strings are `[rw-todo]`; message templates have only en/fr, so `rw` recipients get English.
4. Mobile screens are unit-tested and bundle-exported, not run on a device. There are no push notifications.
5. Local tests used PostgreSQL 16; CI uses 17.

## 6. Things to know
- Shops get WhatsApp/SMS only after a member turns alerts on; otherwise in-app only. Onboarding (agent visit) should ask.
- After 21:00 external messages wait until 07:00, so "within a minute" applies in daytime.
- The migration re-adds the reserved-slug CHECK as `NOT VALID`: an existing shop using `me`, `track`, `stop` or `notifications` keeps its address, but check for one.

## 7. Running it
```bash
cd backend && uv sync && uv run alembic upgrade head
# simplest: JOBS_INLINE_IN_API=true in .env, then just run the API
# production shape: JOBS_BACKEND=dramatiq, then both of
uv run python -m app.workers.runner      # outbox dispatcher and sweeps (run one or more)
uv run dramatiq app.workers.broker       # consumers
```
