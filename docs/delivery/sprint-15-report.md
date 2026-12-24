# Sprint 15 report: Parts Radar II and recommendations

## Sprint 14 audit
Backend, web and alert routing were wired. Fixed:
- **Mobile showed "Find parts" to cashiers** (the API refuses them) and "Supply parts" to every member.
- **Shop dispute push opened a broken screen** (older than S14): the server sent `?id=`, the screen reads `did`.

## Built
| Area | Backend | Web | Mobile |
|---|---|---|---|
| Ask up to five suppliers (picked or automatic) | yes | yes | yes |
| Hold stock, decline, choose, collect, cancel, expiry | yes | yes | yes |
| Alerts for both sides (in-app and push) | yes | yes | yes |
| Supplier answer rate | yes | yes | yes |
| Six-factor recommendation | yes | signed in and tracking link | signed in |
| Repair-or-replace advisor | yes | quotes and device page | quotes and device page |

Decisions: [ADR-0034](../adr/0034-reservations-and-recommendations.md). Migration `0017` adds two tables only.

## Not verified
- No browser or device run; the screens were type-checked, linted, unit-tested and built.
- The new flows have no end-to-end (Playwright or Maestro) test.
- Kinyarwanda strings are `[rw-todo]`; French wants a native check (H-60).
- Advisor thresholds and recommendation weights are judgement, to be checked with users (H-61).
