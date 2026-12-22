# Retro S0–S12 and recalibration

## What the history shows
Sprint branches S1–S11 merged between 2026-12-03 and 2026-12-22, about 20 calendar days, for sprints the plan spaced two weeks apart. Sprint points therefore do **not** measure a human team's velocity, and should not be used to date S13+.

## Went well
- Module boundaries (import-linter), row security and contract tests caught mistakes early.
- Every sprint left a report and ADRs that the next could audit.

## Did not
- "Built" ran ahead of "wired": Sprints 10 and 11 each shipped gaps found only by the following audit.
- Nothing has been exercised on a real phone, host or message provider; the backlog of people-only tasks grows.
- The backend suite takes about 13 minutes.

## Change
1. Do not date Sprints 13–24 yet. The limit is now [human-tasks.md](human-tasks.md): hosting, approvals, legal, pen test, copy, devices.
2. Before new epics, run one stabilisation pass: Playwright and Maestro journeys for every shipped screen, on real devices.
3. A story is done only when a test reaches it from the screen, not only from the API.
4. Speed up the backend suite (database per worker, then `pytest-xdist`).
5. Re-estimate after four weeks of pilot use, from measured support load and defects.
