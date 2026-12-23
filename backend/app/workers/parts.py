"""Parts Radar composition (S14): who hears about what. Used by the API and the hourly sweep."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.notifications import service as notifications
from app.modules.parts import service as parts

SHOP_PARTS_ROLES = ("owner", "manager")


async def notify(
    session: AsyncSession, business_id: UUID, kind: str, *, dedupe: str, **params: object
) -> None:
    """Tell the people who run a supplier's price list. Only codes, counts and ids travel."""
    async with system_context(session):
        await set_rls_context(session, business_id=business_id)
        for user_id in await businesses.member_ids(session, business_id, roles=SHOP_PARTS_ROLES):
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind=kind,
                params={"business_id": str(business_id), **params},
                dedupe_key=f"{kind}:{dedupe}",
            )


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Once a week, remind approved suppliers to confirm what has gone quiet; drop old signals.
    Requires the system context."""
    year, week, _ = now.isocalendar()
    stale = await parts.stale_suppliers(session, now=now)
    for business_id, count in stale:
        await notify(
            session,
            business_id,
            "parts.confirm_due",
            dedupe=f"{business_id}:{year}-{week}",
            count=count,
        )
    await parts.purge(session, now=now)
    return len(stale)
