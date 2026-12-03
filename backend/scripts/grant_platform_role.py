"""Grant a platform role (agent / moderator / admin) to an existing user, by phone.

Runs as the migrator role on purpose: platform roles are an ops action, never an API action.

    uv run python scripts/grant_platform_role.py +250788123456 admin
"""

import asyncio
import sys

from app.core.config import get_settings
from app.core.phone import normalise_phone
from app.db.uuid7 import uuid7
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


async def main(phone: str, role: str) -> int:
    if role not in {"agent", "moderator", "admin"}:
        print("role must be agent|moderator|admin")
        return 2
    e164 = normalise_phone(phone)
    if e164 is None:
        print("invalid phone")
        return 2
    engine = create_async_engine(get_settings().migrator_database_url)
    async with engine.begin() as conn:
        row = (
            await conn.execute(
                text(
                    "SELECT user_id FROM user_identifiers "
                    "WHERE kind = 'phone' AND value_normalised = :p"
                ),
                {"p": e164},
            )
        ).first()
        if row is None:
            print("no such user: they must sign in once first")
            return 1
        await conn.execute(
            text(
                "INSERT INTO roles_platform (id, user_id, role) VALUES (:i, :u, :r) "
                "ON CONFLICT (user_id, role) DO NOTHING"
            ),
            {"i": uuid7(), "u": row[0], "r": role},
        )
        await conn.execute(
            text(
                "INSERT INTO audit_log (id, actor_type, action, entity_type, entity_id, meta) "
                "VALUES (:i, 'system', 'platform_role.granted', 'user', :u, CAST(:m AS jsonb))"
            ),
            {"i": uuid7(), "u": row[0], "m": f'{{"role": "{role}", "via": "cli"}}'},
        )
    await engine.dispose()
    print(f"granted {role}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(main(sys.argv[1], sys.argv[2])))
