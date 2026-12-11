"""Rebuild the whole search index (after a ranking/text change or a bulk import). Safe to repeat.

uv run python scripts/reindex_search.py   (run with the admin database URL: it must see every shop)
"""

import asyncio

from app.db.session import dispose_engine, get_engine
from app.modules.businesses import service as businesses
from sqlalchemy.ext.asyncio import AsyncSession


async def main() -> None:
    async with AsyncSession(get_engine()) as session, session.begin():
        n = await businesses.indexing.reindex_all(session)
    print({"reindexed_shops": n})
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
