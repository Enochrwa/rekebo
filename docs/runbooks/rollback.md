# Rollback

Pick the smallest step that stops the harm.

1. **Flag off** (seconds): disable the failing feature in `/etc/rekebo/prod.env`, `docker compose ... up -d api`.
2. **Previous release** (minutes):
   ```
   export RELEASE_TAG=<previous good tag>
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml pull api worker actors web
   docker compose --env-file /etc/rekebo/prod.env -f infra/docker/compose.prod.yml up -d api worker actors web
   ```
   Safe because migrations are expand-only: the old code runs on the new schema.
3. **Database** only if a migration damaged data. Do **not** downgrade by reflex. Decide with a second person:
   - Additive column/table problem → leave it, roll the app back.
   - Data corrupted → restore into a scratch DB first ([restore-from-backup.md](restore-from-backup.md)), compare, then repair forward with a new migration. `alembic downgrade -1` was rehearsed on a copy before every release (`infra/scripts/migration-rehearsal.sh`), but running it on production drops the new tables' data.
4. **Mobile**: re-point the OTA channel to the previous update (`eas update:republish`). A bad store build cannot be recalled: ship a fix and use `MIN_SUPPORTED_MOBILE_VERSION` to steer people.

Done when: readiness is 200, 5xx ratio under 2% for 15 minutes, the failing flow works for a test account. Tell the channel what you rolled back and why; open the post-mortem.
