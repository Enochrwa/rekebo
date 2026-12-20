"""Plain-SQL aggregates for the weekly summary and the attribution view.

The module owns one table; every figure is a count or a sum over the shop's own tickets, quotes,
requests and reviews. No customer is selected as a person: `customers` is `count(DISTINCT ...)`.
"""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.summaries.models import ShopWeeklySummary


async def measure(
    session: AsyncSession, business_id: UUID, start: datetime, end: datetime
) -> dict[str, Any]:
    p = {"b": business_id, "s": start, "e": end}

    async def one(sql: str) -> Any:
        return (await session.execute(text(sql), p)).one()

    received = await one(
        "SELECT count(*) AS n FROM request_recipients "
        "WHERE business_id = :b AND created_at >= :s AND created_at < :e"
    )
    quotes = await one(
        "SELECT count(*) AS n, "
        "percentile_cont(0.5) WITHIN GROUP (ORDER BY sent_after_seconds) AS median "
        "FROM quotes WHERE business_id = :b AND sent_at >= :s AND sent_at < :e"
    )
    approved = await one(
        "SELECT count(*) AS n, coalesce(sum(t.total_amount), 0) AS value, "
        "count(DISTINCT t.customer_ref) AS customers, "
        "count(*) FILTER (WHERE q.attribution = 'platform') AS platform, "
        "count(*) FILTER (WHERE q.attribution = 'shop_owned') AS shop_owned, "
        "coalesce(sum(t.total_amount) FILTER (WHERE q.attribution = 'platform'), 0) "
        "  AS platform_value "
        "FROM tickets t JOIN quote_snapshots q ON q.id = t.snapshot_id "
        "WHERE t.business_id = :b AND t.approved_at >= :s AND t.approved_at < :e"
    )
    collected = await one(
        "SELECT count(*) AS n, coalesce(sum(total_amount), 0) AS value FROM tickets "
        "WHERE business_id = :b AND status = 'collected' "
        "AND collected_at >= :s AND collected_at < :e"
    )
    reviews = await one(
        "SELECT count(*) AS n, avg(rating)::float AS average FROM reviews "
        "WHERE business_id = :b AND status = 'published' AND created_at >= :s AND created_at < :e"
    )
    return {
        "requests_received": int(received.n),
        "quotes_sent": int(quotes.n),
        "median_first_quote_minutes": (
            round(float(quotes.median) / 60) if quotes.median is not None else None
        ),
        "jobs_approved": int(approved.n),
        "customers": int(approved.customers),
        "value_rwf": int(approved.value),
        "platform_jobs": int(approved.platform),
        "shop_owned_jobs": int(approved.shop_owned),
        "platform_value_rwf": int(approved.platform_value),
        "jobs_collected": int(collected.n),
        "collected_value_rwf": int(collected.value),
        "reviews": int(reviews.n),
        "rating_average": round(reviews.average, 1) if reviews.average is not None else None,
    }


async def active_business_ids(session: AsyncSession) -> list[UUID]:
    rows = await session.execute(text("SELECT id FROM businesses WHERE status = 'active'"))
    return list(rows.scalars())


async def open_disputes(session: AsyncSession, business_id: UUID) -> int:
    return int(
        (
            await session.execute(
                text(
                    "SELECT count(*) FROM disputes WHERE business_id = :b "
                    "AND status IN ('open', 'in_mediation', 'proposed')"
                ),
                {"b": business_id},
            )
        ).scalar_one()
    )


async def insert_once(
    session: AsyncSession, business_id: UUID, week_start: date, metrics: dict[str, Any]
) -> ShopWeeklySummary | None:
    """None when the week was already written (the job can run twice and nothing is doubled)."""
    stmt = (
        insert(ShopWeeklySummary)
        .values(business_id=business_id, week_start=week_start, metrics=metrics)
        .on_conflict_do_nothing(index_elements=["business_id", "week_start"])
        .returning(ShopWeeklySummary.id)
    )
    new_id = (await session.execute(stmt)).scalar_one_or_none()
    return await session.get(ShopWeeklySummary, new_id) if new_id else None


async def history(session: AsyncSession, business_id: UUID, limit: int) -> list[ShopWeeklySummary]:
    rows = await session.execute(
        select(ShopWeeklySummary)
        .where(ShopWeeklySummary.business_id == business_id)
        .order_by(ShopWeeklySummary.week_start.desc())
        .limit(limit)
    )
    return list(rows.scalars())


async def get(session: AsyncSession, summary_id: UUID) -> ShopWeeklySummary | None:
    return await session.get(ShopWeeklySummary, summary_id)


async def approved_jobs(
    session: AsyncSession, business_id: UUID, start: datetime, end: datetime, limit: int
) -> list[Any]:
    """The shop's approved jobs in a window, each with the attribution written on its snapshot.
    A customer shows as a count on the summary; here it is a ticket code, never a name."""
    rows = await session.execute(
        text(
            "SELECT t.id, t.public_code, t.approved_at, t.status, t.total_amount, t.category_id, "
            "q.attribution, q.attribution_basis FROM tickets t "
            "JOIN quote_snapshots q ON q.id = t.snapshot_id "
            "WHERE t.business_id = :b AND t.approved_at >= :s AND t.approved_at < :e "
            "ORDER BY t.approved_at DESC LIMIT :n"
        ),
        {"b": business_id, "s": start, "e": end, "n": limit},
    )
    return list(rows.all())


async def gate_numbers(
    session: AsyncSession, now: datetime, week_ago: datetime, month_ago: datetime
) -> dict[str, Any]:
    """Platform-wide numbers for the milestone gate. Counts only; system role."""
    shops = (
        await session.execute(
            text(
                "SELECT count(DISTINCT business_id) FROM quotes "
                "WHERE sent_at >= :w AND sent_at < :n"
            ),
            {"w": week_ago, "n": now},
        )
    ).scalar_one()
    median = (
        await session.execute(
            text(
                "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY sent_after_seconds) "
                "FROM quotes WHERE sent_at >= :m AND sent_at < :n"
            ),
            {"m": month_ago, "n": now},
        )
    ).scalar_one()
    devices = (
        await session.execute(text("SELECT count(*) FROM devices WHERE status <> 'disposed'"))
    ).scalar_one()
    verified_events = (
        await session.execute(text("SELECT count(*) FROM passport_events WHERE type = 'repaired'"))
    ).scalar_one()
    return {
        "weekly_active_shops": int(shops),
        "quote_response_median_minutes": round(float(median) / 60) if median is not None else None,
        "devices_registered": int(devices),
        "service_events": int(verified_events),
    }
