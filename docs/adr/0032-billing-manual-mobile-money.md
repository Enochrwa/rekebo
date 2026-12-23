# ADR-0032: Subscriptions by manual mobile money, the Rekebo Proof guarantee, shop subdomains

- Status: accepted · Date: 2026-12-23 · Sprint 13 · Builds on [ADR-0013](0013-payments-ledger-entitlements.md), [ADR-0019](0019-pilot-plan-slug-policy-boundaries.md)

## Decisions
1. **A person confirms every payment.** The shop submits a MoMo transaction ID; an admin with `billing.manage` (second step required) types the amount seen on the statement. The amount must match, a transaction ID pays one invoice, and nobody decides for a shop they belong to.
2. **Double-entry ledger now.** Issue: receivable / revenue. Payment: MoMo clearing / receivable. Void: reversal. A deferred trigger refuses unbalanced transactions and entries cannot be changed. These books cover Rekebo's own income only; Rekebo holds no customer funds.
3. **Rekebo Proof, two halves.** No invoice can be created until the shop has received `unlock_enquiries` genuine enquiries (permanent once reached). Each paid 30-day month with fewer than `monthly_guarantee` new ones adds one free month. Free months are not themselves measured.
4. **Genuine enquiry:** a distinct customer whose request was sent to the shop. Walk-ins typed by the shop and requests from its own members do not count.
5. **Pilot exit needs notice (14 days or more)** and only moves a shop to `free` once it is proven.
6. **Lapse:** a renewal invoice 7 days ahead (once per period), `past_due` at the end, `free` after `grace_days`. A submitted payment awaiting our check suspends the downgrade.
7. **The paid plan `plus` ships switched off with no price.** An admin sets it. The app role still cannot write `plans`; one `SECURITY DEFINER` function, usable only from the system context, sets price and availability.
8. **Subdomain** `{slug}.<root>` is the capability `shop.subdomain`, not a new table. It shows the shop page only; all other paths redirect to the main host. The path form stays canonical. `REKEBO_ROOT_DOMAIN` must be set when the web app is **built** and at run time.
9. **No payment inside the mobile app by default** (`MOBILE_BILLING_PAYMENTS_ENABLED=false`), pending a reading of store billing policy.

## Limits
- A month is 30 days. Guarantee counts are by distinct customer per month.
- With more than one paid plan, a plan change takes effect on confirmation and starts after the time already paid; proration is not built.
- The sweep handles 200 items of each kind per run. Unproven shops with expired pilot notice are rechecked every run.
- No receipts, VAT or refunds yet (L-11). PSP collection arrives in S16.
