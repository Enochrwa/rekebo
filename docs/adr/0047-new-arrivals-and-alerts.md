# ADR-0047: New arrivals, drops, saved items and alerts

Status: proposed (2027-01-02). Needs founder review.

## Decision

1. **An arrival is its own object**, not a shop post or a used-device listing. It has a category,
   price, stock, condition, sizes and 1 to 4 photos, and belongs to one shop (module `arrivals`).
2. **Only verified or trusted shops publish**, as with posts (ADR-0046). A shop may publish 20 a
   day. Footwear and clothing are `product` categories added as data.
3. **Drops** are arrivals with a release time up to 60 days ahead. Stock is hidden until then.
   "Notify me" is a request, so it sends a push.
4. **A follow is not consent to be messaged.** Alerts about new items from followed things show in
   the app; push is off until the person switches it on, and waits until 07:00 if raised between
   19:00 and 07:00 Kigali time. At most 3 a day, and 1 per shop. A muted shop sends none.
5. **Saved items** push on restock, and on a price below the lowest the item was ever listed at.
   Raising a price and cutting it back is not a price drop.
6. **Upgrade suggestions are off by default.** They need a device in My Devices and a published
   model with a later release year, same brand and category. They are in-app only and link to
   trade-in. The shop learns nothing about the person's devices.
7. **Nothing is paid or scored.** Order is newest first; drops are soonest first.
8. **Shops see counts only**, rounded up to 5.
9. **Moderation** follows posts: one report per person, staff hide, restore or dismiss.
10. **Retention.** Arrivals untouched for 180 days are deleted, removed or hidden ones after 90.
    Export and erasure cover saved items, reminders, choices, alerts and reports.

## Consequences

- The feature sits behind `SOCIAL_ENABLED`, off outside local and test.
- Suggestions stay empty until release years are curated for device models.
- Announcements go through the outbox in batches of 100, so a large audience takes several passes.
- `arrival_photo` is a new upload purpose on requests only; media status reports it as
  `shop_photo` (ADR-0015).
