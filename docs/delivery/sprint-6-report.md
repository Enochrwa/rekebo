# Sprint 6 report — Tickets, reviews, pilot readiness (backend + web + mobile)

- Branch: `feat/S6-repair-tickets-reviews` · Date: 2026-12-16 · Base: `main` with Sprint 5 merged
- Goal: *a repair is tracked from approval to collection, with photo evidence, and ends in a verified review.*
- Scope note: the plan has no "6A"; this is Sprint 6 (S6-01..S6-08). Sprint 6B (Conversations) is separate and untouched.

## 1. Sprint 5 check (done first)
Clean checkout: backend 262, web 105, mobile 70 tests passed; typecheck clean. Everything in Sprint 5 was in place.

## 2. Delivered
| Item | Backend | Web | Mobile |
|---|---|---|---|
| S6-01 ticket state machine, events, RLS | yes (+DB guards) | repair board, detail | list, detail, moves |
| S6-02 evidence photos by stage, signed URLs | yes | upload, gallery | camera-only capture |
| S6-03 status notifications | yes, customer's channel | alerts link to the repair | alerts link to the repair |
| S6-04 collection confirmation, job summary + warranty card, QR | yes | customer view, public `/w/{code}` | confirm, opens warranty page |
| S6-05 reviews, replies, reports | yes | form, shop replies, moderation queue | form, shop replies, report |
| S6-06 dashboard home + insights v0 | yes | home, insights (managers) | home counters |
| S6-07 pilot kit | baseline SQL, metrics endpoint | | `docs/delivery/pilot-kit/` |
| S6-08 k6 smoke, backups to a second provider | | | `infra/loadtest`, `infra/backup` |

## 3. Beyond the sprint
Auto-close after 7 days; customer cancel before receipt; assign technician; tracking-link holders see the repair read-only; reports for businesses as well as reviews; admin pilot metrics; DB triggers freezing terms, reviews and events.

## 4. Known gaps
- Kinyarwanda strings are `[rw-todo]` placeholders.
- Warranty card stays a "job summary" until the accountant confirms receipt rules.
- k6 and the backup drill were written and reviewed, not run against real staging or a second provider.
- Mobile opens the warranty page in the browser (`EXPO_PUBLIC_WEB_URL`, falls back to the API URL); it does not download the card.
- Non-code items (PSP paperwork, NCSA, Meta templates) and the real-phone pilot repair are outside this code.
