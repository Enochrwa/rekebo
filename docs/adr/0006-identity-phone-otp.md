# ADR-0006: Own phone-OTP identity with rotating refresh tokens

- Status: Accepted (Sprint 0 may amend with pinned versions)
- Date: 2026-12-02

## Context
Phone-first users; residency law; avoid per-SMS vendor lock and foreign identity processors.

## Decision
Phone OTP via WhatsApp or SMS behind NotificationChannel; JWT access (15 min) + opaque rotating refresh with reuse detection; httpOnly cookie on web, SecureStore on mobile; users have multiple identifiers; staff/admin MFA (passkey/TOTP) from S11.

## Consequences
+ Full control, residency-friendly. − We own security of auth (mitigated by threat model, tests, pen-test gate).
