# ADR-0046: Follow, feed, shop posts and consent to offers

Status: proposed (2027-01-01). Needs founder review, and counsel on the sending rules (H-104).

## Decision

1. **Following is private and is not consent.** A person follows a shop, a device model or a
   category. Following only changes what their feed shows. Shops see a follower count, never names.
2. **Ranking is newest first.** No score and no paid position. The feed holds shop posts and
   published used-device listings from followed things. Following a category includes the
   categories inside it.
3. **Only verified or trusted shops post.** `basic` is awarded automatically for a complete
   profile, so it is not enough. Owners and managers publish; 5 posts a day per shop.
4. **Moderation.** Any signed-in person may report a post once. Staff with `business.moderate`
   hide (with a reason the shop sees), restore or dismiss. Nothing is hidden automatically, so a
   group cannot silence a shop by reporting it.
5. **Retention.** Published posts are deleted after 365 days, removed or hidden ones after 90,
   with photos no other post uses. Follows and reports are deleted on account erasure.
6. **Consent to offers is its own ledger** (`marketing_consents`), apart from the opt-ins for
   repair messages. Each grant stores channel, wording version, language and hash, source, IP hash
   and time. A trigger allows one change only: revocation. The app role cannot delete.
7. **Sending rules** (as the sprint plan records RURA 001/R/STD-CMR/RURA/018):
   - nothing from 19:00 to 07:00 Kigali time unless the person separately agreed to it, and their
     own quiet hours apply too; checked when queued and again when the message leaves;
   - every offer names the shop, says why the number gets it, and offers a free stop in
     Kinyarwanda and another language (`STOP`, `HAGARIKA`, or a link);
   - a stop takes effect at once and is confirmed once; held offers are dropped;
   - `END`, `CANCEL`, `UNSUBSCRIBE` and `QUIT` end offers only, and only for someone who agreed,
     so those words in a repair chat still reach the shop;
   - at most 2 offers to one person in 24 hours, and one offer per shop in 7 days.
8. **Off by default.** `MARKETING_SENDS_ENABLED=false`, and outside local/test it also needs
   `MARKETING_LEGAL_REFERENCE`. Follow, feed and posts sit behind `SOCIAL_ENABLED` (on only in
   local/test until pilot shops are active).
9. **No promotional push** in this sprint. Push and in-app follower notices are S30-04.

## Consequences

- `post_photo` is a new upload purpose (request side only). Media status responses report it as
  `shop_photo`, so the `/v1` response values do not grow (ADR-0015).
- A hidden post's photos stay reachable by their direct address until retention removes them.
- A shop learns "fewer than 5" instead of an exact small audience, so a count cannot point at a
  person.
- The daily cap counts offers by when they were queued, so offers held overnight can arrive on the
  same morning as newer ones.
- After a phone number changes, the old consent no longer sends. The person saves the choice again.
