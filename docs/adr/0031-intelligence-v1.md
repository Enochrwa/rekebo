# ADR-0031: Intelligence v1 — profiles, truth labels, health checks, reminders, impact

- Status: accepted · Date: 2026-12-22 · Sprint 12

## Decisions
1. **Profiles live beside `device_models`**, in `device_model_profiles`, owned by the `intelligence` module. Drafts are hidden by row security. Manufacturer figures require a source (database check). Nothing is seeded: we do not invent specifications.
2. **One truth vocabulary** (`app/core/truth.py`). A test walks OpenAPI and fails on a response with a known claim field and no `truth_label`. The list of claim fields is explicit: **a new kind of claim must be added to it**. Web and mobile show labels only through `TruthLabel`.
3. **Health checks are rules, not a model.** Answers become findings through a table in `pure.py`; the result is Reported. The part the Passport already understands is recorded as an `assessed` event; the screenshot reuses the private device-document upload and never enters the signed history.
4. **Reminders are opt-in**, stored per person, planned and sent by the hourly sweep. Sent and dismissed reminders never return; cancelled ones can. Each goes to the in-app inbox; WhatsApp/SMS follow only through the existing channel opt-ins and quiet hours. The switch itself is the consent record; it is not written to the consent ledger.
5. **Impact is computed on read**: each device with a standing shop-recorded repair counts once at a typical mass for its category (method `v0-2026-12`). Always Estimated. The public total is hidden below 10 devices.
6. **Repair statistics** per model are hidden below 5 devices, per model and per component.
7. Web and mobile both curate profiles (shared parsing in `@rekebo/validators`) and show the owner their screenshot.

## Consequences and limits
- Impact and repair statistics read every matching Passport event per request. Fine for the pilot; materialise them when this shows in p95.
- Masses are not sourced from a study. Replace them before quoting any figure externally (H-45).
- The sweep handles 200 due reminders per run, and one failure rolls back that run's batch; it retries an hour later.
- Health checks are kept until account erasure; no separate retention period is set.
