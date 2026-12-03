from datetime import timedelta

import pytest
from app.core import clock
from app.core.idempotency import purge_expired as purge_idempotency
from app.modules.identity.service import purge_expired_identity
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from tests.conftest import sign_in

pytestmark = pytest.mark.db


async def test_purge_removes_only_data_past_retention(
    make_env, migrated: AsyncEngine, app_engine: AsyncEngine
) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    fresh = await sign_in(env)  # live session + fresh OTP challenge must survive

    async with migrated.begin() as conn:
        uid = fresh["user"]["id"]
        await conn.execute(
            text(
                "INSERT INTO otp_challenges (id, identifier, purpose, channel, code_hash, expires_at, created_at) "
                "VALUES (gen_random_uuid(), '+250780000001', 'login', 'console', decode(repeat('00',32),'hex'), "
                "now() - interval '25 hours', now() - interval '25 hours')"
            )
        )
        await conn.execute(
            text(
                "INSERT INTO sessions (id, user_id, family_id, refresh_hash, family_created_at, last_seen_at, expires_at) "
                "VALUES (gen_random_uuid(), :u, gen_random_uuid(), decode(repeat('01',32),'hex'), "
                "now() - interval '100 days', now() - interval '99 days', now() - interval '8 days')"
            ),
            {"u": uid},
        )
        await conn.execute(
            text(
                "INSERT INTO idempotency_keys (principal, key, request_hash, expires_at) "
                "VALUES ('ip:test', 'expired-key-0001', decode(repeat('02',32),'hex'), now() - interval '1 hour')"
            )
        )

    async with AsyncSession(app_engine) as s, s.begin():
        counts = await purge_expired_identity(s, now=clock.utcnow())
        idem = await purge_idempotency(s, now=clock.utcnow())
    assert counts["otp_challenges"] >= 1 and counts["sessions"] >= 1 and idem >= 1

    async with migrated.connect() as conn:
        live = (
            await conn.execute(text("SELECT count(*) FROM sessions WHERE user_id = :u"), {"u": uid})
        ).scalar_one()
        stale = (
            await conn.execute(
                text("SELECT count(*) FROM otp_challenges WHERE identifier = '+250780000001'")
            )
        ).scalar_one()
    assert live == 1 and stale == 0  # the live session is untouched

    clock.advance(timedelta(days=100))  # far future: now the live session is purgeable too
    async with AsyncSession(app_engine) as s, s.begin():
        again = await purge_expired_identity(s, now=clock.utcnow())
    assert again["sessions"] >= 1
