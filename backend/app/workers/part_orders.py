"""Who hears about a part request (S15). Used by the API and the hourly sweep."""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.notifications import service as notifications
from app.modules.parts.service import orders

ROLES = ("owner", "manager")


async def tell(session: AsyncSession, events: Sequence[orders.Event]) -> None:
    """Only ids travel: no titles, notes or prices."""
    for event in events:
        async with system_context(session):
            await set_rls_context(session, business_id=event.business_id)
            for user_id in await businesses.member_ids(session, event.business_id, roles=ROLES):
                await notifications.notify_in_app(
                    session,
                    user_id=user_id,
                    kind=event.kind,
                    params={
                        "business_id": str(event.business_id),
                        "order_id": str(event.request_id),
                    },
                    dedupe_key=f"{event.kind}:{event.line_id}",
                )


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Requires the system context."""
    events = await orders.expire(session, now=now)
    await tell(session, events)
    return len(events)
