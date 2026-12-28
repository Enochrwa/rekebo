# ADR-0040: Fleet: organisations, bulk import, group quotes and department reports

Status: proposed (Sprint 21). Human task H-83.

## Context
S21 asks for organisations, bulk import, group quotes and department reports (PRD E17), towards the Stage 7 gate of ten institutions. An institution is a customer with many devices and several people, not a shop.

## Decision
**Organisations** (school, clinic, NGO, office) are their own tenant, separate from businesses. Roles are admin, manager and viewer; admins and managers write. People are invited by phone number and accept themselves. A person may belong to three organisations they created, with 25 members and 100 departments each.

**Verification is by staff.** An unverified organisation holds up to 100 devices and one open request of 20 lines; a verified one 1,000 devices (staff may set 1 to 5,000) and five requests of 100 lines. Renaming or changing the kind removes verification and the higher device limit. An organisation cannot close while it holds devices.

**Devices** are ordinary Passports owned by the organisation (`owner_ref` `o:<id>`, no user), so history, hand-over codes and disposal work as for a person. Asset tag, custodian, department, price and purchase date are the organisation's own notes.

**Import** takes at most 500 rows pasted or read from CSV, parsed on the device by `packages/validators`. A check run reports every bad row and saves nothing. The real run is all or nothing unless the person chooses to skip bad rows.

**Group quotes.** A request is shown to verified shops in the district that handle those kinds of device; at most 15 are notified, in an order that differs per request. A shop sees the organisation's kind and district, the note and each device's category, brand, model and problem. It does not see serials, IMEIs, custodians or asset tags. Name and phone are shown only to the shop whose quote is accepted. One quote per shop, priced per device; unpriced devices drop out on award. A shop that is not active and verified, or that shares a person with the organisation, cannot be chosen. Once decided, only the chosen shop sees how the work goes.

**Work** is reported per device by the chosen shop and confirmed by the organisation, or confirmed automatically after 14 days. Only confirmed work enters the Passport. Before any work is reported the organisation may call the request off; afterwards it may stop the devices still waiting, and what was reported stays on the record. Open requests lapse after 14 days.

**Reports** count devices, disposals, devices in work, repairs and spend by department and by kind, and list devices repaired three times or more. Spend is what the chosen shop quoted for work it reported done. CSV export leaves out serials and IMEIs and neutralises spreadsheet formulas.

No money moves through Rekebo.

## Consequences and limits
- Spend is a quoted figure, not proof of payment.
- Automatic confirmation favours the shop if nobody at the organisation looks.
- A shop may guess who a request is from, using the kind, district and note. The forms warn about what is shared.
- Shops beyond the 15 notified must open their Fleet list to see a request.
- There is no dispute path: if the organisation rejects reported work and stops the rest, the shop keeps the record but has no way to answer in the app.
- There is no deadline on awarded work; the organisation ends it.
- All new tables are written by server code only; shops may read their own quotes.
