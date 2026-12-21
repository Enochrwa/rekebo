"""Sign everyone out (runbook: docs/runbooks/rotate-keys-and-revoke-sessions.md).

    uv run python scripts/revoke_all_sessions.py --yes [--staff-only]

Every refresh token stops working at once; access tokens die within 15 minutes. People sign in
again with a phone code. Recorded in the audit log.
"""

import argparse
import asyncio

import structlog
from app.core.clock import utcnow
from app.db.session import dispose_engine, get_engine
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

log = structlog.get_logger()


async def main(staff_only: bool) -> int:
    now = utcnow()
    where = "AND user_id IN (SELECT user_id FROM roles_platform)" if staff_only else ""
    async with AsyncSession(get_engine()) as session, session.begin():
        await session.execute(text("SELECT set_config('app.platform_roles', 'system', true)"))
        result = await session.execute(
            text(
                "UPDATE sessions SET revoked_at = :now, revoked_reason = 'admin' "  # noqa: S608
                f"WHERE revoked_at IS NULL {where}"
            ),
            {"now": now},
        )
        count = result.rowcount or 0  # type: ignore[attr-defined]
        await session.execute(
            text(
                "INSERT INTO audit_log (id, action, entity_type, actor_type, meta, at) "
                "VALUES (gen_random_uuid(), 'sessions.revoke_all', 'system', 'system', "
                "CAST(:meta AS jsonb), :now)"
            ),
            {"meta": f'{{"count": {count}, "staff_only": {str(staff_only).lower()}}}', "now": now},
        )
    log.info("revoke_all_sessions", count=count, staff_only=staff_only)
    print(f"revoked {count} sessions")
    await dispose_engine()
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--yes", action="store_true", required=True)
    parser.add_argument("--staff-only", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.staff_only))
