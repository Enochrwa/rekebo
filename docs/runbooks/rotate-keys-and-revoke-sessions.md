# Rotate keys and revoke sessions

## Sign everyone out (suspected token theft, staff departure, lost laptop)
```
cd /opt/rekebo/backend
uv run python scripts/revoke_all_sessions.py --yes              # everyone
uv run python scripts/revoke_all_sessions.py --yes --staff-only # platform staff only
```
Refresh tokens die at once; access tokens within 15 minutes. People sign in again with a code. The action is written to the audit log. Staff also have to pass their authenticator again (the verification stamp lives on the session).

## JWT signing key
1. Generate a new Ed25519 key, set `JWT_PRIVATE_KEY_PATH` to it and `JWT_ACTIVE_KID` to a new id.
2. Put the **old public key** in `JWT_VERIFY_KEYS={"old-kid": "<pem>"}` so tokens signed before still verify.
3. Deploy. After 15 minutes (access TTL) remove the old key from `JWT_VERIFY_KEYS` and deploy again. If the old key leaked, skip the grace: remove it at once and revoke all sessions.

## Field-encryption KEK
1. New key: `FIELD_ENCRYPTION_KEK_BASE64=<new>`, `FIELD_ENCRYPTION_KEY_ID=kek-2`.
2. Move the old one to `FIELD_RETIRED_KEKS={"kek-1": "<old base64>"}` — **never delete it** until every row is re-encrypted. Rows carry their `key_id`, so old rows still decrypt.
3. Authenticator secrets, device identifiers and similar fields re-encrypt when next written. Keep the retired key for as long as any row references it (`SELECT DISTINCT key_id FROM mfa_factors` and the device tables).

## Never rotate
`BLIND_INDEX_PEPPER_BASE64` — changing it breaks every lookup by phone or serial. If it leaked, plan a re-indexing migration with the whole team.

## Messaging and PSP credentials
Rotate at the provider, update `/etc/rekebo/prod.env`, `up -d api worker`, send a test code. Revoke the old credential only after the test passes.

## SMS webhook secrets (no gap in delivery)
These travelled in URLs that the edge logged before S25, so rotate them once even without an incident.
1. New value: `openssl rand -hex 32`.
2. Set `SMS_INBOUND_SECRET=<new>` and `SMS_INBOUND_SECRET_PREVIOUS=<old>` (same for `SMS_DLR_SECRET`), then `up -d api`.
3. Change the callback URL in the SMS provider's dashboard to `?secret=<new>`.
4. Send a test reply, then remove the `_PREVIOUS` values and `up -d api` again.
5. Remove old secrets from existing logs: `rm /var/log/caddy/api*.log*` on the app host, after keeping any lines an investigation needs.

A provider or relay that can set headers should send `X-Webhook-Secret` and use a URL without a query.

## Internal API token
`INTERNAL_API_TOKEN` in `prod.env` and `web.env` must match; it only exempts the web server from rate limits. Change both and `up -d api web`.
