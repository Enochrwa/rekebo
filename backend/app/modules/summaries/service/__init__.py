"""Weekly shop value summary and attribution (S8-04)."""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.db.outbox import enqueue
from app.db.rls import set_rls_context, system_context
from app.modules.summaries import repo
from app.modules.summaries.models import ShopWeeklySummary

READY = "summary.ready"
KIGALI = timezone(timedelta(hours=2))  # Africa/Kigali has no daylight saving
SEND_AFTER_HOUR = 7  # Monday morning, local time


def week_of(day: date) -> date:
    return day - timedelta(days=day.weekday())


def bounds(week_start: date) -> tuple[datetime, datetime]:
    start = datetime(week_start.year, week_start.month, week_start.day, tzinfo=KIGALI)
    return start.astimezone(UTC), (start + timedelta(days=7)).astimezone(UTC)


def last_finished_week(now: datetime) -> date | None:
    """The Monday of the week that just ended, once it is Monday morning in Kigali."""
    local = now.astimezone(KIGALI)
    if local.weekday() != 0 or local.hour < SEND_AFTER_HOUR:
        return None
    return week_of(local.date()) - timedelta(days=7)


def has_activity(metrics: dict[str, Any]) -> bool:
    return any(
        metrics[k] for k in ("requests_received", "quotes_sent", "jobs_approved", "jobs_collected")
    )


async def week_metrics(
    session: AsyncSession, business_id: UUID, week_start: date
) -> dict[str, Any]:
    start, end = bounds(week_start)
    metrics = await repo.measure(session, business_id, start, end)
    metrics["open_disputes"] = await repo.open_disputes(session, business_id)
    return metrics


async def live_week(session: AsyncSession, business_id: UUID, now: datetime) -> dict[str, Any]:
    """This week so far. Never stored: the stored rows are the finished weeks."""
    week_start = week_of(now.astimezone(KIGALI).date())
    metrics = await week_metrics(session, business_id, week_start)
    return {"week_start": week_start, "metrics": metrics, "finished": False}


async def history(session: AsyncSession, business_id: UUID, limit: int) -> list[ShopWeeklySummary]:
    return await repo.history(session, business_id, limit)


async def attribution(
    session: AsyncSession,
    business_id: UUID,
    *,
    since: date,
    until: date,
    limit: int = 100,
) -> dict[str, Any]:
    if until <= since or (until - since).days > 366:
        raise AppError("summary.bad_range", status=422, title="Choose a range of up to a year")
    start, _ = bounds(since)
    end, _ = bounds(until)
    rows = await repo.approved_jobs(session, business_id, start, end, limit)
    platform = [r for r in rows if r.attribution == "platform"]
    return {
        "jobs": rows,
        "platform_jobs": len(platform),
        "shop_owned_jobs": len(rows) - len(platform),
        "platform_value_rwf": sum(int(r.total_amount) for r in platform),
        "shop_owned_value_rwf": sum(int(r.total_amount) for r in rows if r not in platform),
    }


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """On Monday morning write last week for every active shop that had any activity, then queue
    the message. The unique (shop, week) row makes a second run a no-op."""
    week_start = last_finished_week(now)
    if week_start is None:
        return 0
    written = 0
    async with system_context(session):
        for business_id in await repo.active_business_ids(session):
            metrics = await week_metrics(session, business_id, week_start)
            if not has_activity(metrics):
                continue
            row = await repo.insert_once(session, business_id, week_start, metrics)
            if row is None:
                continue
            written += 1
            await enqueue(session, READY, {"summary_id": str(row.id)})
    return written


async def load_for_worker(session: AsyncSession, summary_id: UUID) -> ShopWeeklySummary | None:
    async with system_context(session):
        return await repo.get(session, summary_id)


async def scope(session: AsyncSession, business_id: UUID) -> None:
    await set_rls_context(session, business_id=business_id)


GATE_SHOPS = 30
GATE_QUOTE_MEDIAN_MINUTES = 120
GATE_DEVICES = 500


async def gate(session: AsyncSession, *, now: datetime) -> dict[str, Any]:
    """Where the milestone-3 gate stands: 30 shops active each week, a typical first quote in
    under two hours, and progress toward 500 registered devices."""
    async with system_context(session):
        n = await repo.gate_numbers(session, now, now - timedelta(days=7), now - timedelta(days=30))
    median = n["quote_response_median_minutes"]
    return {
        **n,
        "targets": {
            "weekly_active_shops": GATE_SHOPS,
            "quote_response_median_minutes": GATE_QUOTE_MEDIAN_MINUTES,
            "devices_registered": GATE_DEVICES,
        },
        "met": {
            "weekly_active_shops": n["weekly_active_shops"] >= GATE_SHOPS,
            "quote_response_median_minutes": median is not None
            and median < GATE_QUOTE_MEDIAN_MINUTES,
            "devices_registered": n["devices_registered"] >= GATE_DEVICES,
        },
    }
