# Sprint 30 report: new arrivals

Date: 2027-01-02. Branch: `feat/S30-new-arrivals`, based on `main` with the Ubudozi design system.

## Check of Sprint 29 before starting

On `main` (before the design system merge): 583 backend tests, 231 web and 202 mobile tests, lint,
types, import contracts and model drift passed. Two gaps were found and fixed: a hidden post could
not be restored from the moderation screen, and phones could not tag a post with a category or
model. S29-02 to S29-05 were otherwise wired.

## Delivered

| Story | What |
|---|---|
| S30-01 | Arrival posts by verified shops: API, web and mobile |
| S30-02 | Footwear and clothing categories (migration `0028`) |
| S30-03 | Upcoming drops with "Notify me" and a countdown |
| S30-04 | Follower alerts in the app, push on request, daily and per-shop caps |
| S30-05 | Restock and price-drop alerts on saved items |
| S30-06 | Opt-in "newer model" suggestion from My Devices, linked to trade-in |

Beyond the plan: arrivals and drops on the public shop page (still no JavaScript there), search and
filters by category and condition, a followed-only list, reports and staff moderation, retention,
export and erasure, and a late announcement when an item published with no stock gets its first.

## Checks

593 backend tests, 231 web and 204 mobile tests, lint, types, 32 import contracts, model drift,
`pip-audit`, `pnpm audit` (no high or critical), i18n parity and the API client check passed.
Web shared JavaScript is 169.6 KB of 190; the Android bundle is 4,522 KB of 4,800.
The public shop page and `/arrivals` were viewed at 360 px in light and dark on a local stack.
The API change is additive.

## Not done

- No walk-through on a physical phone, and no real push was delivered.
- Arrivals with real photos were not looked at in the browser.
- Staff moderation of arrivals is on the web only.
- Most new Kinyarwanda strings are marked `[rw-todo]`.
- Suggestions need curated release years before anyone sees one.

## Settings

`SOCIAL_ENABLED`, `ARRIVALS_DAILY_LIMIT`, `ARRIVAL_RETENTION_DAYS`,
`ARRIVAL_REMOVED_RETENTION_DAYS`. Migration `0028` adds five tables and new categories.
