# Sprints 27 and 28

## Done
- S27-04: `deploy` workflow (staging, then approved production). Not yet run against a real host (H-26).
- S27-06: `infra/alert-relay` (WhatsApp), with tests. Not yet run against Meta (H-25).
- S28-01: `robots.txt`, `sitemap.xml`, indexing policy (`indexable` on the public shop API).
- S28-02: `/rw`, `/en`, `/fr` addresses with `hreflang` for platform pages.
- S28-03: offline notice and service worker.
- S28-04: Android bundle 4,638 → 4,221 KB (budget 4,800): apps no longer bundle Zod.
- S28-05: README, ADR index and architecture notes corrected.

## Fixed on the way
- `/legal/privacy` and `/legal/terms` answered 500 in Kinyarwanda, the default language.
- Web users in Kinyarwanda saw `[rw-todo]` before untranslated text. It now shows plain English.
- Tests that failed depending on what earlier tests left in the shared database.

## Not done
- S27-01 to S27-03 (separate repositories, contract sync run, published packages): left to the owner.
- S27-05 (key files, worker health): delivered in the Sprint 26 follow-up.
- **S28-06 Kinyarwanda: not done.** It needs a native copywriter; about 3,500 entries await one.

## To know before separating the repositories
- `compose.prod.yml` uses one `RELEASE_TAG` for the backend and web images; separate repositories will need two.
- The exported backend and web folders have no `release` or `deploy` workflow of their own.
- Web app manifest has no icons yet, so it cannot be installed from the browser.
