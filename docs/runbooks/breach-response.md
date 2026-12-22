# Breach response

**Clock: NCSA must hear within 48 hours of confirming that personal data was exposed** (Law 058/2021). Notify affected people without undue delay.

1. **Contain** (first hour): revoke sessions ([rotate-keys-and-revoke-sessions.md](rotate-keys-and-revoke-sessions.md)), rotate the exposed secret, turn off the affected feature by flag, block the source at Caddy. Preserve logs and a disk snapshot before cleaning up.
2. **Assess**: which data classes (C1–C4), how many people, which period, what was readable (the database hashes phones and encrypts identifiers; media may be readable). `audit_log` and the request logs (`request_id`, no personal data) show what was touched.
3. **Decide** with the data-protection lead and a second person: is it a notifiable breach? When unsure, notify.
4. **Notify**: NCSA (template in the launch checklist), then affected users by WhatsApp/SMS with: what happened, what data, what we did, what they should do, a contact. Shops affected get a call.
5. **Fix**: root cause, regression test, security finding recorded.
6. **Post-mortem** within 5 working days; add actions to the backlog with owners and dates.
