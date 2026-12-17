# Sprint 6B report — Conversations (backend + web + mobile)

- Branch: `feat/S6B-conversations` · Date: 2026-12-17 · Base: `main` with Sprint 6 merged
- Goal: *a customer and a shop talk about one request, quote or repair without seeing each other's number.*
- Design: [ADR-0024](../adr/0024-conversations.md)

## Delivered
| Item | What |
|---|---|
| C-01 domain | Threads, messages, read state, blocks, saved replies; forced RLS; isolation tests |
| C-02 API | Send, cursor list, mark read, `Idempotency-Key`, up to 3 photos, rate and length limits |
| C-03 bridge | Alerts through the customer's or shop's channels and quiet hours; signed WhatsApp and secret-guarded SMS replies land in the thread, once |
| C-04 safety | Masked contact, report, block, audited moderation view, retention, no bodies in logs |
| C-05 web | Shop inbox and thread, customer chat on request and tracking pages, "Ask a question" on quotes, unread badges, quick replies, moderation queue |
| C-06 mobile | Inbox and thread for both sides, links from request, quote and shop request screens, unread badges, quick replies |

## Beyond the sprint
SMS replies as well as WhatsApp; photos; shops' own saved replies; "needs a reply" filter and unread tile; phone-number warning while typing; retry that cannot double-post; automatic hint when a reply cannot be matched.

## Exit criterion
Covered by `backend/tests/conversations` with simulated provider webhooks. It has **not** been run against real WhatsApp or SMS providers.

## Known gaps
- Kinyarwanda strings are `[rw-todo]` placeholders. Quick-reply wording needs a native review too.
- Nothing works over real WhatsApp until Meta approves the number and the templates `rekebo_message_shop` and `rekebo_message_customer`.
- No end-to-end browser test and no run on a physical phone.
- The mobile app has no chat for people without an account; they use the tracking page on the web.
- Saved replies can be managed on web only.
- The CI `oasdiff` step was not run locally; a local comparison of the two specs found no removed paths or fields, no new response enum values and no new required inputs.
