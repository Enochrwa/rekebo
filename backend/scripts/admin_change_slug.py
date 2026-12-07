"""Support action: change a shop's address OUTSIDE the owner's free window. The old address keeps
redirecting forever. Runs with the admin DB role (BYPASSRLS).

    uv run python scripts/admin_change_slug.py <business-id> <new-slug> "ticket #123: owner typo"
"""

import asyncio
import sys
from uuid import UUID

from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.businesses.service import admin_change_slug
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine


async def main(business_id: str, slug: str, note: str) -> int:
    url = get_settings().database_url.replace("rekebo_app", "rekebo_admin")
    engine = create_async_engine(url)
    try:
        async with AsyncSession(engine) as session, session.begin():
            biz = await admin_change_slug(
                session, business_id=UUID(business_id), new_slug=slug, actor_note=note, now=utcnow()
            )
            print(f"slug is now {biz.slug}")
    except AppError as exc:
        print(f"refused: {exc.code} {exc.extra}")
        return 1
    finally:
        await engine.dispose()
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(__doc__)
        sys.exit(2)
    sys.exit(asyncio.run(main(*sys.argv[1:])))
