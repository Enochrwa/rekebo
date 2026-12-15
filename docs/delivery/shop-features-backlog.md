# Shop features backlog and early SEO

Ideas for what every registered shop can get, ordered by how much each helps a shop win and keep customers. Nothing here is committed to a sprint unless the sprint plan says so. Written 2026-12-15.

## 1. Conversations (proposed as Sprint 6B)

Why: today a customer and a shop can compare quotes but cannot ask "does it come with a case?" or "is it ready?" without leaving Rekebo. When they leave, the conversation, the agreement and the evidence move to WhatsApp where the platform cannot see them, and attribution, reviews and disputes lose their record.

Design choices that keep it small and safe:
- **A thread belongs to something**: a request, a quote or a repair. No free-floating chat, no contact list.
- **WhatsApp stays the main channel.** Rekebo is the record and the bridge: messages are delivered by the notification module, and a WhatsApp reply is written back into the thread. This is not a competing chat app.
- **Masked by default.** Phone numbers stay hidden unless the customer chose to share them (existing consent rule).
- **Moderation from day one**: report, block, admin review with audit, retention aligned with data-model §7.
- **No realtime infrastructure at first**: polling or server-sent events.

Risks: WhatsApp business-initiated messages need approved templates, and replies are only free inside the 24-hour window; abuse and harassment need an owner on the moderation side before launch; message content is personal data under Law 058/2021 (counsel to confirm retention).

## 2. Other shop features, in suggested order

| Idea | What the shop gets | Already planned? | Suggested timing |
|---|---|---|---|
| Page and call analytics | Views, call taps, WhatsApp taps, quotes sent and won, time to first quote | Counts only in S6 (dashboard insights v0) | Log the click events now, charts S6–S8 |
| Quick replies and canned quotes | Re-use common repairs as one-tap quote lines | Quote templates from catalogue (S5) | Extend with Conversations |
| Job cards, warranty cards, receipts | Printable card with QR, labelled "job summary" until receipt rules are confirmed | S6-04 | As planned |
| Reviews and a "review us" link or QR | Reputation that the shop owns | S6-05 | As planned |
| Customer list and follow-ups | Repeat customers, "battery check in 6 months" reminders to those who opted in | Reminders S12 | After pilot data |
| Appointment slots / walk-in queue | Fewer wasted trips, a visible waiting list | No | Stage 4, if pilot shops ask |
| Shareable promo cards | A picture made from the catalogue for WhatsApp status | No | Cheap after S12, needs a designer |
| Light stock list and parts radar | Know and show what parts are in stock | Parts Radar S14 | As planned |
| Payment links and deposits | Mobile-money deposit on approval | S16–S18 | As planned |

Decide with pilot shops, not by guessing: after the first 10 shops are using Duka, ask each which of these they already do by hand on paper or WhatsApp.

## 3. SEO: what is cheap now and expensive later

Present state (checked in the repository): Duka pages are server-rendered with canonical URL, Open Graph and Twitter tags; tracking and stop pages are noindexed. **Missing:** `robots.txt`, `sitemap.xml`, structured data, language alternates, and any page that targets a search such as "phone screen repair Kimironko".

Do before the pilot (about two points each):
1. `robots.txt` and a generated `sitemap.xml` (indexable shops, with `lastmod`), split into several files once there are many. Disallow tokens, dashboards, search result pages with parameters.
2. **Structured data** on each Duka page: `LocalBusiness` with name, address area, geo, opening hours, phone, sameAs. Add `aggregateRating` only from verified reviews, never before they exist.
3. **Language strategy.** Today language comes from cookie, then `Accept-Language`. Crawlers send neither, so Kinyarwanda and French versions of a page would never be indexed. Give platform pages locale prefixes (`/rw`, `/en`, `/fr`, already allowed in frontend-and-mobile §2) with `hreflang`. Shop pages stay on `/{slug}` in the shop's own language.
4. **Reserve the URL space now.** Landing pages need routes, and a new top-level route must be added to the reserved-slug list before it ships. Reserve the prefix for category and district pages in the same change.
5. A written **indexing policy**: only shops past a minimum bar (hours, location, at least one photo, tier above none) are indexable; the rest are `noindex` so thin pages do not drag the site down.

Do from Sprint 8 on, when there is real data:
6. **Programmatic landing pages**, one per category and district (for example phone repair in Kimironko), listing real verified shops with last-confirmed prices. Publish a page only when it has at least three qualifying shops. Pages without real content are the main way to damage a new site's ranking.
7. Page performance stays under the existing budgets (≤150 KB, LCP ≤2.5 s); they are also a ranking input.
8. Verify the domain in Google Search Console and Bing Webmaster Tools before launch and watch coverage and queries weekly.

Non-code, parallel track: help each shop link its Duka page from its Google Business Profile and keep name, address and phone identical everywhere; ask for reviews through the review link, not by paying for them.

Expectations: in Rwanda most discovery is word of mouth and WhatsApp, so the link preview card matters as much as ranking. Treat Kinyarwanda and French search terms as a chance to be first rather than a volume play.
