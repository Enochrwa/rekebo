# ADR-0039: Second-Life II: trade-in offers, the Device Value Tracker and the resale view

Status: proposed (Sprint 20). Human task H-79.

## Context
S20 asks for a trade-in and upgrade flow, a Device Value Tracker with ranges, confidence and date, and a resale share view. ADR-0034 says Rekebo does not guess market prices.

## Decision
**Trade-in.** An owner asks about a device in their Passport: condition checklist, district, optional note, optionally a listing they want to upgrade to. Verified or trusted shops in that district and kind of work may offer (an upgrade request goes only to the listing's shop). One live offer per shop, ten per request. No shop gets the owner's name or number. No photos are collected. No money moves through Rekebo.

After accepting, the owner gives the shop a Passport hand-over code. The shop may first propose a different amount; the owner agrees or the trade-in ends. Completion is the Passport transfer itself. Open requests lapse after 14 days, accepted ones after 7.

**Value (`value-v1`).** Only prices observed on Rekebo for the same device model in the last 180 days: completed trade-ins, sold listings, and listings still confirmed for sale. Resale and trade-in ranges are separate. A range needs 3 prices from 2 shops, counts at most 5 per shop, and is the middle half. Below that, nothing is shown. Confidence is low when no money changed hands or conditions had to be mixed. Every value is labelled estimated and dated. History is computed from the same observations, not stored snapshots.

**Resale view.** A share link can include the value (`include_value` in, `value_included` out; stored with the scopes). It is not a new `scope` value because installed clients treat that list as closed. The value is read from `GET /v1/public/shared/{token}/value`; it never includes what the owner paid.

## Consequences and limits
- With little data most devices show "not enough data". That is intended.
- The per-shop cap and two-shop floor limit manipulation but do not stop two colluding shops.
- With only two or three shops, a shop may infer roughly what another paid.
- Asking prices are what sellers ask, and history uses a listing's current price.
- A free-text note can hold personal details; the form warns against it.
