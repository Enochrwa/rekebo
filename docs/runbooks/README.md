# Runbooks

Written for someone woken at night. Each one: **when**, **do this**, **how to know it worked**,
**who to tell**. Commands assume the app host (`/opt/rekebo`) unless stated.

| Runbook | Use it when |
|---|---|
| [incident-triage.md](incident-triage.md) | Any page. Start here: severity, first five minutes, who owns what |
| [deploy.md](deploy.md) | Releasing a tag to staging or production |
| [rollback.md](rollback.md) | A release is bad: API errors, failed readiness, broken web |
| [restore-from-backup.md](restore-from-backup.md) | Data lost or corrupted; the monthly restore drill |
| [rotate-keys-and-revoke-sessions.md](rotate-keys-and-revoke-sessions.md) | Key leak, staff departure, suspected token theft |
| [otp-provider-outage.md](otp-provider-outage.md) | People cannot get sign-in codes; message failures; OTP cost spike |
| [whatsapp-template-rejected.md](whatsapp-template-rejected.md) | Meta rejects or pauses a message template |
| [data-subject-requests.md](data-subject-requests.md) | Export, correction or deletion requests that need a human |
| [breach-response.md](breach-response.md) | Personal data may have been exposed (NCSA clock: 48 h) |
| [lost-mfa-device.md](lost-mfa-device.md) | A staff member lost the phone with their authenticator |
| [onboard-new-vps.md](onboard-new-vps.md) | Adding or replacing an app, data or observability host |
| [payments.md](payments.md) | Online payment stuck, unapplied money, callback failures |

Drill log (paste the JSON printed by the scripts): [drill-log.md](drill-log.md).
