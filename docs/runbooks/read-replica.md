# Read replica

The application needs nothing but `DATABASE_READ_URL`. Without it, everything reads the primary.

## Set up a streaming standby (PostgreSQL 16, same major version and PostGIS on both)
1. On the primary: `CREATE ROLE repl REPLICATION LOGIN PASSWORD '…';` and allow
   `host replication repl <standby ip>/32 scram-sha-256` in `pg_hba.conf`; reload.
2. On the standby, with an empty data directory:
   `pg_basebackup -h <primary> -U repl -D $PGDATA -R -X stream`, then start PostgreSQL.
3. Check `SELECT pg_is_in_recovery();` is true there, then set `DATABASE_READ_URL` (the
   `rekebo_app` role, never the migrator) and restart the API.

## When `WorkerHeartbeatStale` fires
The worker is not running or cannot write. Check its logs. Reads fall back to the primary by
themselves, so this is not urgent for users, but sweeps and messages also stop.

## Turn the replica off
Unset `DATABASE_READ_URL` and restart.
