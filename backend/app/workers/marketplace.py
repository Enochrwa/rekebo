"""Second-Life composition (S19): who hears about what. Used by the API and the hourly sweep."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.marketplace import service as marketplace
from app.modules.notifications import service as notifications

ROLES = ("owner", "manager")


async def notify(
    session: AsyncSession, business_id: UUID, kind: str, *, dedupe: str, **params: object
) -> None:
    """Only codes, counts and ids travel."""
    async with system_context(session):
        await set_rls_context(session, business_id=business_id)
        for user_id in await businesses.member_ids(session, business_id, roles=ROLES):
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind=kind,
                params={"business_id": str(business_id), **params},
                dedupe_key=f"{kind}:{dedupe}:{user_id}",
            )


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Once a week, remind shops whose listings are about to drop out of sight.
    Requires the system context."""
    year, week, _ = now.isocalendar()
    found = await marketplace.quiet_shops(session, now=now)
    for business_id, count in found:
        await notify(
            session,
            business_id,
            "listing.confirm_due",
            dedupe=f"{business_id}:{year}-{week}",
            count=count,
        )
    return len(found)
