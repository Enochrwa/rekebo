# Sprint 29 report: follow, consent and feed

Date: 2027-01-01. Branch: `feat/S29-follow-consent-feed`.

## Check of Sprint 28 before starting

On `main`: 558 backend tests, the web and mobile tests, lint, types, import contracts and model
drift all passed. On a running stack, `robots.txt`, `sitemap.xml`, the `/rw`, `/en` and `/fr`
addresses with their alternates, the service worker and the offline page answered. The Android
bundle was 4,221 KB of 4,800 KB. S28-06 (Kinyarwanda copy) is still open because it needs a
native writer.

## Delivered

| Story | What |
|---|---|
| S29-01 | ADR-0046 |
| S29-02 | Follow shops, device models and categories: API, web, mobile |
| S29-03 | Consent to offers per channel, with proof, history and one-tap withdrawal |
| S29-04 | Send rules on the existing delivery pipeline, off until switched on |
| S29-05 | Newest-first feed on web and mobile |

Beyond the plan: posts with up to 4 photos, reports and staff moderation, news on the public shop
page (still no JavaScript there), muting one shop's offers, an audience preview before sending,
frequency caps, retention, and coverage in data export and erasure.

Exit criteria, both covered by tests in `backend/tests/social`: a follower sees a shop's post;
nobody gets a promotion without opting in.

## Not done

- **Nothing is sent to real people.** Sends are off until H-104 and H-106.
- Staff moderation of posts is on the web only.
- Kinyarwanda strings are marked `[rw-todo]`, including the consent wording, which shows in English
  until translated. The stop confirmation and offer templates exist in English and French.
- No walk-through on a physical phone, and no real WhatsApp or SMS provider was called.
- The RURA rules here follow the sprint plan and secondary summaries, not a legal reading.

## Settings

`SOCIAL_ENABLED`, `MARKETING_SENDS_ENABLED`, `MARKETING_LEGAL_REFERENCE`, `MARKETING_DAILY_CAP`,
`MARKETING_SHOP_INTERVAL_DAYS`, `POSTS_DAILY_LIMIT`, `FOLLOW_LIMIT`, `POST_RETENTION_DAYS`,
`POST_REMOVED_RETENTION_DAYS`. Migration `0027` is expand-only.
