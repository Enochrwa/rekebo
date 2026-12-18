# ADR 0025 — Device Passport (Sprint 7)

- Status: accepted · Date: 2026-12-18 · Sprint 7 · Builds on [ADR-0011](0011-passport-events.md) (chain format)

## Context
Sprint 7 adds the first customer-visible Passport: a registry of devices, a history that cannot be quietly rewritten, and a QR page anyone can scan. It must hold identifiers (IMEI, serial) without being a database of them, and must never reveal who owns a device.

## Decisions
1. **Identifiers are encrypted and blind-indexed.** IMEI and serial are stored with AES-256-GCM; the record id is bound in as associated data, so a ciphertext copied to another row will not open. Duplicates are found with a keyed HMAC (the blind index), never by decrypting. Keys: a key-encryption key per `key_id` (old ones stay readable after rotation) and a separate pepper. Local and test use derived keys; every other environment must set them or the app will not start. Only the last four digits are ever returned by the API.
2. **IMEI gets a check-digit test; a number can belong to one active device.** A disposed device frees its number. An identifier is added once and is never replaced (a "correction" event records any move).
3. **History is an append-only hash chain, signed by the platform.** One chain per device. Each entry's hash covers the previous hash plus RFC 8785 canonical JSON of its facts; an Ed25519 signature (`signer_type = platform_on_behalf`) covers the hash. Database triggers refuse UPDATE, DELETE and TRUNCATE for every role. Because a database owner can bypass a trigger, the chain is also checked on read (public page, owner page) and nightly for every device. A failed check shows as "failed" in the UI and as an entry in the admin integrity page. Public keys are published at `/v1/public/passport-keys`.
4. **No personal data in the chain.** Payloads hold component, part grade, counts and flags. Names, phone numbers, prices and notes live in ordinary tables that can be erased.
5. **Honest labels.** Owner answers and unverified shops' work are *Reported*. A verified or trusted shop's inspection is *Inspected*. Nothing in this sprint is *Measured*.
6. **A collected repair writes itself.** When a customer confirms collection (or it is confirmed automatically) a worker records a `repaired` event, once per request. If the customer has no registered device, a provisional one is created under their phone; signing in with that phone attaches it to the account. The customer can later say "that was my other phone" and the repair moves, with a `correction` on both chains.
7. **Redaction on the public page** (`/p/{code}`): model, month of registration, redacted history, chain verdict. No owner, identifiers, price, receipt, notes or health answers. The owner can hide history entirely. The page is server-rendered without JavaScript, `noindex`, and uncached.
8. **Share grants.** A link grant (two public codes as token, only its SHA-256 is stored) or a shop grant (by shop address), each with a scope of identity, health and history, an expiry (at most 90 days), at most 10 active, revocable, with last-viewed time. A shop with a job on the device, or a grant, may read it; only a shop with a job or a `history` grant may add events.
9. **Shop events and corrections.** Verified shops can add `inspected`, `part_replaced` and `upgraded`. A shop cannot edit or delete: it adds a `correction` for its own entry (wrong device, wrong component, entered by mistake), once.
10. **Transfers** are in the data model and API (a 48-hour code; the new owner gets the history, not the old owner's notes, price, receipt or grants). The sprint plan places transfer in Sprint 8; it was finished early because it shares every table.
11. **Additive API only.** Receipt photos have their own upload endpoints (ADR-0015), not a new media purpose in an existing response.

## Consequences
Keys must be provisioned and backed up before real devices are registered; losing the key-encryption key makes stored identifiers unreadable (duplicates would still be caught by the blind index). A leaked signing key lets someone forge entries, so rotation adds a key id and keeps verifying old ones. Legal review (L-02/L-03) should confirm that IMEI counts as personal data and that the retention in `security-and-privacy.md` covers it.
