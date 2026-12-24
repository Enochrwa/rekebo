# payments integration

Adapters for `app.core.payments.PaymentProvider`. They must not import module internals.

- `sandbox.py`: no money moves; outcomes are chosen by the payer's number. Never in production.

Adding a licensed aggregator (long-lead item L-08): write one adapter with `collect`, `status`
and `parse_event`, add its settings to `Settings`, return it from `build_payment_provider`, and
run `tests/payments` against it with the provider's sandbox keys.
