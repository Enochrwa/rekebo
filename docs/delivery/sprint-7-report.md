# Sprint 7 report — Device Passport (backend + web + mobile)

- Branch: `feat/S7-passport` · Date: 2026-12-18 · Base: `main` with Sprint 6 and 6B merged
- Goal: *scan a QR on a warranty card and see a redacted, verifiable history.*
- Design: [ADR-0025](../adr/0025-device-passport.md)

## Sprint 6 check before starting
Sprint 6 was in place and wired: quote approval opens the ticket, the sweeps run, web and mobile reach repairs, reviews and messages. Clean `main` passed every check (297 backend tests, 122 web, 79 mobile). Two backend features had no screen, and both are now closed:
- **Assign a technician** (`/businesses/{id}/tickets/{tid}/assign`): card on the shop repair view, web and mobile, shown to owners and managers only.
- **Restore a hidden review** (`/admin/reviews/{id}/restore`): "Reviews that were hidden" list in the admin reports page.

## Delivered
| Item | What |
|---|---|
| S7-01 | Device models seed, devices, ownership history, AES-GCM identifiers with record-bound context, blind index, key rotation, IMEI check digit |
| S7-02 | Canonical JSON, hash chain, Ed25519 signatures, immutability triggers, read-time and nightly verification, public keys endpoint, `public_code` |
| S7-03 | Register flow on web and mobile: receipt photo (private), guided condition questions, all labelled *Reported* |
| S7-04 | Collected repair writes a `repaired` event by worker (idempotent), a provisional device if none is linked, backfill sweep, warranty page links to the Passport |
| S7-05 | Public `/p/{code}` and share `/s/{token}` pages (no JavaScript, redacted), link and shop share grants with scope, expiry, revoke, last viewed |

## Beyond the sprint
Ownership transfer (planned for S8); linking a repair to the right device and moving it later; shop-side Passport panel on a repair, shared-devices list, shop events and corrections; private owner notes; condition updates; disposal; admin integrity page with a run-now button; guest-to-account device merge; WhatsApp share of the QR link; plus the two Sprint 6 loose ends above.

## Exit criterion
`backend/tests/devices/test_passport_journey.py` runs it end to end: an approved repair is collected, the warranty page gives the Passport code, the public page shows one `repaired` event with a verified chain, the signature checks against the published key, and no phone number or amount appears.

## Checks
Backend: pytest, ruff, mypy, import-linter (22 contracts), alembic upgrade/downgrade/check. Web: typecheck, lint, 138 tests, production build. Mobile: typecheck, lint, 87 tests, export. API changes are additive only; client regenerated.

## Known gaps
- Not exercised with real devices, real object storage or a Playwright run in this environment.
- Kinyarwanda strings are `[rw-todo]` placeholders; the French copy needs a native read too.
- Production needs the Passport key settings (`.env.example`) provisioned and backed up before any real registration.
- Device model seed has names only (no specs).
- Calendar: the two-week S6B shift is applied to S7–S24 in the plan table; later sprint headings keep old dates until replanned.
- Remaining S7-R reserve is for pilot bug fixes found after real use.
