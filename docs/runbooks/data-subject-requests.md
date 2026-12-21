# Data-subject requests

People use the app (Settings → Privacy): export, delete (14-day grace, cancellable), withdraw consent. Those run by themselves in the worker (`data_rights`). A human steps in when:

- **They cannot sign in** (lost number): verify identity out-of-band (call the registered shop line, match an invoice or Passport they can read out). Never change a number on a message alone. Two staff members approve; record the reason in the audit log.
- **Correction**: shops edit their own data; for others use the admin tools and log it.
- **Request to the NCSA/regulator or by a lawyer**: forward to the data-protection lead; answer within 30 days.

Check a deletion happened: the user row is anonymised, identifiers, sessions, MFA factors, push tokens and notification preferences are gone; Passport events keep the device history without the person (ADR-0026). Audit rows stay (legal basis: security).
