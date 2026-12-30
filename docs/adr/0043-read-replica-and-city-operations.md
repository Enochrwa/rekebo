# ADR-0043: Read replica and city operations

Status: accepted (Sprint 23)

## Decision
- `ReadDbSession` is for reads that may be seconds old. It is always a READ ONLY transaction and
  uses the primary when no replica is set, or the replica is unreachable or behind by more than
  `READ_REPLICA_MAX_LAG_SECONDS`.
- Lag is the age, seen on the replica, of a stamp the worker writes on the primary every 5 s. If
  the worker stops, the stamp ages and reads go to the primary (alert `WorkerHeartbeatStale`).
- Only the city dashboard uses it for now. Public search moves over after production measurements.
- A "city" is a district. Each has a stage (planned, pilot, live) and a shop target; flags use the
  Stage 2 gates (most requests quoted, median under two hours). Counts only, staff only.
- Kiswahili: `sw.json` holds what a translator has delivered; a test keeps keys and placeholders in
  step. `sw` is not a selectable language.
