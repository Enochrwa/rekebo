# ADR-0034: Requests to suppliers, reservations, repair recommendation and repair-or-replace advice

Status: accepted (Sprint 15). Builds on [ADR-0033](0033-parts-radar.md) and [ADR-0022](0022-honest-quote.md).

## Requests and reservations
1. A shop (owner, manager, technician) asks **up to five** approved suppliers, one line each. It picks
   the listings, or the server picks: can fill the quantity, within price, nearest, freshest.
2. A supplier answers with a price and a hold of 1–72 hours, or declines. A hold **takes the quantity
   off the listing's stock**; release, decline, cancel and expiry put it back; collection leaves it off.
   A listing's `stock_qty` therefore means *free* stock.
3. Choosing one offer releases every other. A request nobody can still fill closes at once.
4. Every transition locks the request, then its lines, then listings, so stock is never held twice.
5. No money moves through Rekebo. Payment and delivery are between the two shops.
6. A supplier's "answered X of Y" (90 days, shown from three requests) counts an unanswered line only
   after 24 hours, and not one the asking shop withdrew first.
7. Notices carry ids only. Both tables have `business_id`, forced RLS, and system-only writes.

## Repair Recommendation Engine (`six-factor-v1`)
ADR-0022 refused a combined ranking until there was a written, defensible rule. This is it.
Factors: **price, part quality, time, warranty, distance, shop track record** (verification tier plus
approved jobs, capped at ten). The customer picks a priority (balanced, price, quality, speed, nearby),
which sets fixed weights in `intelligence/service/recommend.py`.
- A factor unknown for any quote, or equal across all, is dropped for all; weights are rescaled.
- The answer is an order with each quote's strengths, weaknesses and the weights used. **No score is
  published.** Results within 3% are called "about equal".
- Plan, payment and promotion are not inputs. Only open, unexpired quotes count; two are needed.
- It never approves anything, and the side-by-side factors stay as before.

## Repair-or-Replace Advisor (`repair-replace-v1`)
The person gives the repair price and what a comparable device would cost them. Rekebo **does not guess
market prices**. Cost ratio sets the base; age, software support end date, recent shop-recorded repairs
and stated condition adjust it (`intelligence/service/advisor.py`). A repair dearer than a replacement
is never advised. A swollen battery on the last health check is shown as a safety warning, not scored.
The thresholds are judgement, not measurement: labelled **estimated**, to be revisited with real data.
Nothing is stored.

## Not done
Cash deposits for holds, supplier ratings, and advice learned from outcomes.
