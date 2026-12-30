"""Agent payout automation (S23): the hourly pass, and telling agents."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.rls import system_context
from app.modules.notifications import service as notifications
from app.modules.payouts import service as payouts

KIGALI = ZoneInfo("Africa/Kigali")


def month_start(now: datetime) -> datetime:
    return now.astimezone(KIGALI).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def sweep(session: AsyncSession, settings: Settings, *, now: datetime) -> dict[str, int]:
    """Void what lost standing, accrue what is new, and batch everything from earlier months."""
    if not settings.agent_payouts_enabled:
        return {"voided": 0, "accrued": 0, "payouts": 0}
    async with payouts.ops_context(session):
        voided = await payouts.void_ineligible(session, now=now)
        accrued = await payouts.accrue(
            session, amount=settings.agent_payout_rwf, currency="RWF", now=now
        )
        made = await payouts.build(
            session, before=month_start(now), minimum=settings.agent_payout_min_rwf, now=now
        )
    return {"voided": voided, "accrued": accrued, "payouts": len(made)}


async def tell_paid(session: AsyncSession, user_id: UUID | None, payout_id: UUID) -> None:
    if user_id is None:
        return
    async with system_context(session):
        await notifications.notify_in_app(
            session,
            user_id=user_id,
            kind="agent.payout_paid",
            params={"payout_id": str(payout_id)},
            dedupe_key=f"agent.payout_paid:{payout_id}",
        )
