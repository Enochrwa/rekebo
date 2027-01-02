"""Queries over arrivals and the tables people own around them."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.arrivals.models import (
    Arrival,
    ArrivalAlert,
    ArrivalPreference,
    ArrivalReport,
    ArrivalWatch,
)

Cursor = tuple[datetime, UUID]


async def arrival(session: AsyncSession, arrival_id: UUID, *, lock: bool = False) -> Arrival | None:
    return await session.get(Arrival, arrival_id, with_for_update=lock or None)


async def by_ids(session: AsyncSession, ids: list[UUID]) -> list[Arrival]:
    if not ids:
        return []
    rows = await session.execute(select(Arrival).where(Arrival.id.in_(ids)))
    return list(rows.scalars())


async def of_shop(
    session: AsyncSession, business_id: UUID, *, before: Cursor | None, limit: int
) -> list[Arrival]:
    query = select(Arrival).where(Arrival.business_id == business_id, Arrival.status != "removed")
    if before:
        query = query.where(tuple_(Arrival.released_at, Arrival.id) < before)
    query = query.order_by(Arrival.released_at.desc(), Arrival.id.desc()).limit(limit)
    return list((await session.execute(query)).scalars())


async def created_since(session: AsyncSession, business_id: UUID, since: datetime) -> int:
    query = select(func.count()).where(
        Arrival.business_id == business_id, Arrival.created_at > since
    )
    return int((await session.execute(query)).scalar_one())


async def browse(
    session: AsyncSession,
    *,
    now: datetime,
    upcoming: bool,
    category_ids: list[UUID] | None,
    condition: str | None,
    term: str | None,
    business_id: UUID | None,
    following: tuple[list[UUID], list[UUID], list[UUID]] | None,
    cursor: Cursor | None,
    limit: int,
) -> list[Arrival]:
    """Published arrivals: on sale newest first, or upcoming soonest first."""
    query = select(Arrival).where(Arrival.status == "published")
    query = query.where(Arrival.released_at > now if upcoming else Arrival.released_at <= now)
    if category_ids is not None:
        query = query.where(Arrival.category_id.in_(category_ids))
    if condition:
        query = query.where(Arrival.condition == condition)
    if term:
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        query = query.where(Arrival.title.ilike(f"%{escaped}%", escape="\\"))
    if business_id:
        query = query.where(Arrival.business_id == business_id)
    if following is not None:
        shops, categories, models = following
        wanted: list[ColumnElement[bool]] = [
            Arrival.business_id.in_(shops),
            Arrival.category_id.in_(categories),
            Arrival.device_model_id.in_(models),
        ]
        query = query.where(or_(*wanted))
    key = tuple_(Arrival.released_at, Arrival.id)
    if upcoming:
        if cursor:
            query = query.where(key > cursor)
        query = query.order_by(Arrival.released_at, Arrival.id)
    else:
        if cursor:
            query = query.where(key < cursor)
        query = query.order_by(Arrival.released_at.desc(), Arrival.id.desc())
    return list((await session.execute(query.limit(limit))).scalars())


async def newer_than(
    session: AsyncSession, *, model_ids: list[UUID], now: datetime, limit: int
) -> list[Arrival]:
    if not model_ids:
        return []
    query = (
        select(Arrival)
        .where(
            Arrival.status == "published",
            Arrival.released_at <= now,
            Arrival.quantity > 0,
            Arrival.device_model_id.in_(model_ids),
        )
        .order_by(Arrival.released_at.desc(), Arrival.id)
        .limit(limit)
    )
    return list((await session.execute(query)).scalars())


# --- watches ----------------------------------------------------------------------------------


async def watch(
    session: AsyncSession, user_id: UUID, arrival_id: UUID, kind: str
) -> ArrivalWatch | None:
    query = select(ArrivalWatch).where(
        ArrivalWatch.user_id == user_id,
        ArrivalWatch.arrival_id == arrival_id,
        ArrivalWatch.kind == kind,
    )
    return (await session.execute(query)).scalar_one_or_none()


async def watches_of(session: AsyncSession, user_id: UUID, *, limit: int) -> list[ArrivalWatch]:
    query = (
        select(ArrivalWatch)
        .where(ArrivalWatch.user_id == user_id)
        .order_by(ArrivalWatch.created_at.desc(), ArrivalWatch.id)
        .limit(limit)
    )
    return list((await session.execute(query)).scalars())


async def watch_count(session: AsyncSession, user_id: UUID) -> int:
    query = select(func.count()).where(ArrivalWatch.user_id == user_id)
    return int((await session.execute(query)).scalar_one())


async def watchers(
    session: AsyncSession, arrival_id: UUID, kind: str, *, after: UUID | None, limit: int
) -> list[UUID]:
    query = select(ArrivalWatch.user_id).where(
        ArrivalWatch.arrival_id == arrival_id, ArrivalWatch.kind == kind
    )
    if after:
        query = query.where(ArrivalWatch.user_id > after)
    query = query.order_by(ArrivalWatch.user_id).limit(limit)
    return list((await session.execute(query)).scalars())


async def watch_counts(session: AsyncSession, ids: list[UUID]) -> dict[tuple[UUID, str], int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(ArrivalWatch.arrival_id, ArrivalWatch.kind, func.count())
        .where(ArrivalWatch.arrival_id.in_(ids))
        .group_by(ArrivalWatch.arrival_id, ArrivalWatch.kind)
    )
    return {(r[0], r[1]): int(r[2]) for r in rows}


# --- preferences and alerts -------------------------------------------------------------------


async def preference(session: AsyncSession, user_id: UUID) -> ArrivalPreference | None:
    query = select(ArrivalPreference).where(ArrivalPreference.user_id == user_id)
    return (await session.execute(query)).scalar_one_or_none()


async def upgrade_subscribers(
    session: AsyncSession, *, after: UUID | None, limit: int
) -> list[UUID]:
    query = select(ArrivalPreference.user_id).where(ArrivalPreference.upgrade_suggestions)
    if after:
        query = query.where(ArrivalPreference.user_id > after)
    query = query.order_by(ArrivalPreference.user_id).limit(limit)
    return list((await session.execute(query)).scalars())


async def alerted(
    session: AsyncSession,
    user_id: UUID,
    arrival_id: UUID,
    reasons: tuple[str, ...],
    since: datetime,
) -> bool:
    query = (
        select(ArrivalAlert.id)
        .where(
            ArrivalAlert.user_id == user_id,
            ArrivalAlert.arrival_id == arrival_id,
            ArrivalAlert.reason.in_(reasons),
            ArrivalAlert.sent_at > since,
        )
        .limit(1)
    )
    return (await session.execute(query)).first() is not None


async def follow_alerts_since(
    session: AsyncSession, user_id: UUID, business_id: UUID, since: datetime
) -> tuple[int, int]:
    """Follow alerts in the window: from all shops, and from this one."""
    query = (
        select(
            func.count(),
            func.count().filter(Arrival.business_id == business_id),
        )
        .select_from(ArrivalAlert)
        .join(Arrival, Arrival.id == ArrivalAlert.arrival_id)
        .where(
            and_(
                ArrivalAlert.user_id == user_id,
                ArrivalAlert.reason == "new",
                ArrivalAlert.sent_at > since,
            )
        )
    )
    total, shop = (await session.execute(query)).one()
    return int(total), int(shop)


async def delete_alerts_before(session: AsyncSession, before: datetime) -> None:
    await session.execute(delete(ArrivalAlert).where(ArrivalAlert.sent_at < before))


# --- reports and retention ---------------------------------------------------------------------


async def report_by(session: AsyncSession, arrival_id: UUID, user_id: UUID) -> ArrivalReport | None:
    query = select(ArrivalReport).where(
        ArrivalReport.arrival_id == arrival_id, ArrivalReport.reporter_user_id == user_id
    )
    return (await session.execute(query)).scalar_one_or_none()


async def open_reports(session: AsyncSession, *, limit: int) -> list[tuple[UUID, str]]:
    rows = await session.execute(
        select(ArrivalReport.arrival_id, ArrivalReport.reason)
        .where(ArrivalReport.resolved_at.is_(None))
        .order_by(ArrivalReport.created_at)
        .limit(limit)
    )
    return [(r.arrival_id, r.reason) for r in rows]


async def open_reports_of(session: AsyncSession, arrival_id: UUID) -> list[ArrivalReport]:
    rows = await session.execute(
        select(ArrivalReport).where(
            ArrivalReport.arrival_id == arrival_id, ArrivalReport.resolved_at.is_(None)
        )
    )
    return list(rows.scalars())


async def hidden(session: AsyncSession, *, limit: int) -> list[Arrival]:
    rows = await session.execute(
        select(Arrival)
        .where(Arrival.status == "hidden")
        .order_by(Arrival.ended_at.desc(), Arrival.id)
        .limit(limit)
    )
    return list(rows.scalars())


async def stale(
    session: AsyncSession, *, untouched_before: datetime, ended_before: datetime, limit: int
) -> list[Arrival]:
    rows = await session.execute(
        select(Arrival)
        .where(
            or_(
                and_(Arrival.updated_at < untouched_before, Arrival.released_at < untouched_before),
                Arrival.ended_at < ended_before,
            )
        )
        .limit(limit)
    )
    return list(rows.scalars())


async def photos_in_use(session: AsyncSession, photo_ids: list[UUID]) -> set[UUID]:
    if not photo_ids:
        return set()
    rows = await session.execute(
        select(Arrival.photo_ids).where(Arrival.photo_ids.overlap(photo_ids))
    )
    return {p for ids in rows.scalars() for p in ids}
