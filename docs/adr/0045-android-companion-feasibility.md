# ADR-0045: Android companion agent (feasibility)

Status: proposed (Sprint 24)

| Signal | Normal app | Note |
|---|---|---|
| Brand, model, OS version, RAM | Yes | Shown by the probe screen |
| Free storage, battery level, charging | Likely, with more APIs | Not in the probe |
| Battery health or cycle count | Unreliable | Varies by Android version and maker |
| IMEI, serial number | No | Restricted to privileged apps |
| Screen, speaker, sensor tests | Only as guided steps | The person reports the result |

The table is from platform knowledge and has not been checked on pilot devices.

## Decision
- Ship only the probe (`COMPANION_PROBE_ENABLED`, off): read and shown on the phone, sent nowhere.
- Do not build a background agent. Nothing gets a "Measured" label from this.
- Revisit when shops report which readings would change a repair decision.
