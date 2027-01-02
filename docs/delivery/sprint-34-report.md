# Sprint 34 report: design integration I (shared components and customer journey)

Date: 2027-01-02. Branch: `feat/S34-design-integration`, on `main` after Sprint 30.

## S34-01: screen inventory

Before this sprint most screens drew their own buttons, fields and cards with utility classes.

| Surface | Now | Still styled by hand |
|---|---|---|
| Web | Every page uses the shared page frame, headings, buttons, inputs and cards (`ubudozi.css`, `components/ui`) | Tables and one-off layouts on admin and shop screens; chat bubbles |
| Mobile | Buttons, fields, chips, cards, badges, empty states and headers come from `src/ui` | Inner rows on the quote builder, disputes, device timeline and market screens use the shared corner but not `Card` |

## Delivered

| Story | What |
|---|---|
| S34-02 | Shared web components: button, field, select, text area, card, badge, page header, empty, loading and error states, journey stitches, shop avatar, icons |
| S34-03 | Mobile: new button variants, fields, filled chips, cards, token-only tier badge, illustrated empty state, themed headers |
| S34-04 | Find, shop page, request form and quote comparison |
| S34-05 | Repairs, devices, passport, messages, sign-in and account |
| S34-06 | Phone tab bar at the thumb, one top bar on wide screens |

Beyond the plan: a "For you now" home on web and mobile backed by `GET /v1/me/home`; the same
styling carried onto shop, admin and arrivals web pages (a head start on S35 and S36); repair
progress as stitches for customers and shops; and a fix for a crash on "My devices" caused by three
screens sharing its query cache key.

## Checks

231 web and 206 mobile tests, lint and types. Web shared JS 169.6 KB (budget 190), CSS 8.4 KB
(budget 30). The 3 browser end-to-end journeys passed. Android bundle 4529 KB (budget 4800). Backend: 595 of 596 tests in a parallel run;
`test_feed_follows_groups_and_models_newest_first_in_pages` failed there and passed when its file
ran alone. Ruff, mypy and 32 import contracts passed.

Web screens were checked at 360 px in light and dark on a sample of customer screens.

## Not checked

- The mobile app on a device or emulator, so its layout has not been seen.
- Wide-screen layouts, 200% text and screen readers.
- Kinyarwanda copy: new strings are marked `[rw-todo]` for a native copywriter.
