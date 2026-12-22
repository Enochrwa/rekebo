# Support playbook (launch)

Who answers people when something goes wrong, how fast, and when to bring in engineering. Owner: the support lead named in [human-tasks.md](human-tasks.md) H-32.

## Channels and hours
Phone and WhatsApp line for shops and customers, in Kinyarwanda, French and English. Hours and holiday cover are agreed at the go/no-go. Always give people a reference they can quote: the request id or the `X-Request-Id` they see in the app's error details.

## Never do
Never ask for a sign-in code, an authenticator code or a recovery code. Never change a phone number on a message alone. Never promise a repair outcome: Rekebo records and mediates, the shop repairs.

## First answers
| Situation | Do |
|---|---|
| "No sign-in code" | Check the dashboard for message failures; if the provider is down, engineering switches channel ([otp-provider-outage.md](../runbooks/otp-provider-outage.md)). If only this person: confirm the number, wait for the resend countdown, try the other channel |
| "I changed my phone/number" | Identity check out-of-band, two staff approve, log it ([data-subject-requests.md](../runbooks/data-subject-requests.md)) |
| Staff lost their authenticator | [lost-mfa-device.md](../runbooks/lost-mfa-device.md) |
| Shop disputes a review | Reviews are removed only for rule breaks; use the moderation queue with the shop owner's evidence |
| Customer and shop disagree on a repair | Point them to the dispute flow in the app; a moderator mediates and records the outcome |
| Stolen device report | Follow the device-report flow; no police action is promised until L-14 is in place |
| Someone asks to see or delete their data | Settings → My data and privacy; if they cannot sign in, the data-subject runbook |
| Suspected data exposure | Stop. Tell engineering and the data-protection lead at once ([breach-response.md](../runbooks/breach-response.md)); the 48-hour clock starts when it is confirmed |

## Escalation
SEV1/SEV2 ([incident-triage.md](../runbooks/incident-triage.md)): page engineering on call. SEV3: ticket with the request id, what the person did, device and app version.

## Weekly
Review the top five reasons people contacted support; each becomes a fix, a better message in the app, or a line here.
