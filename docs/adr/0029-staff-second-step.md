# ADR 0029 — Second step for platform staff (Sprint 11)

- Status: accepted · Date: 2026-12-21 · Follows [ADR-0006](0006-identity-phone-otp.md) and the threat model in [security-and-privacy.md](../architecture/security-and-privacy.md)

## Context
Staff (admin, moderator, agent) can see and change other people's data. Their only proof of identity was a phone code, which a SIM swap defeats. The threat model promised "MFA for staff/admin" by launch. Staff are few, work on phones and laptops, and some are in the field with weak connections.

## Decisions
1. **Authenticator app (TOTP, RFC 6238) plus single-use recovery codes.** Works offline, costs nothing per sign-in, and is understood by every authenticator app. Not SMS (the thing we are protecting against), not email.
2. **Stamp on the session, not on the token.** `sessions.mfa_verified_at` is set when a device passes the check and copied to the next token on every refresh, so a person is asked once per window (12 h) per device, not once per refresh. Reading the stamp from the database means a reset or revocation takes effect at once.
3. **Closed until verified.** Every staff route returns `403 mfa.enrolment_required` or `mfa.step_up_required` until the device verifies. The check runs after the role check so people without the role learn nothing. The web and mobile apps show the setup or code screen instead of the staff area.
4. **Abuse limits.** A code works once (`last_used_step`); five wrong codes lock the factor for five minutes (the failure is committed even though the request errors); the secret is envelope-encrypted with the field key; recovery codes are stored only as keyed hashes.
5. **Staff cannot turn it off.** Everyone else may turn it on and off. Anyone who has it on is asked again before exporting or deleting their data.
6. **Lost phone.** Recovery code, or another admin (who has passed the second step) resets it with a reason; all of that person's devices lose their stamp and the action is audited. The only-admin case is covered by a documented break-glass step ([lost-mfa-device.md](../runbooks/lost-mfa-device.md)).
7. **Enforcement is a setting** that is on outside local/test; production and staging refuse to start with it off.

## Not decided here: passkeys
The `kind` column allows a second factor type later. Passkeys (WebAuthn) were left out of Sprint 11: they need native modules and domain association on the phone and careful test coverage of attestation, and the sprint's goal was to close the SIM-swap gap with the smallest reliable change. Revisit after launch.

## Consequences
- Every staff member needs an authenticator app and safe storage for ten recovery codes before they can work in production.
- Agents in the field need to pass the check once per 12 hours per phone; they can do it offline with the app because the code is generated locally and verified when the connection returns.
- Staff data written by the second step is covered by erasure and excluded from exports.
