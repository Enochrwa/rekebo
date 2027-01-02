from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.requests.models import (
    GuestSession,
    RequestRecipient,
    ServiceRequest,
    ShopRequestSettings,
)


async def get(
    session: AsyncSession, request_id: UUID, *, lock: bool = False
) -> ServiceRequest | None:
    query = select(ServiceRequest).where(ServiceRequest.id == request_id)
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def by_code(session: AsyncSession, public_code: str) -> ServiceRequest | None:
    rows = await session.execute(
        select(ServiceRequest).where(ServiceRequest.public_code == public_code)
    )
    return rows.scalar_one_or_none()


async def mine(
    session: AsyncSession, customer_ref: str, *, before: UUID | None, limit: int
) -> list[ServiceRequest]:
    query = select(ServiceRequest).where(ServiceRequest.customer_ref == customer_ref)
    if before:
        query = query.where(ServiceRequest.id < before)
    rows = await session.execute(query.order_by(ServiceRequest.id.desc()).limit(limit))
    return list(rows.scalars())


async def count_for_phone_since(session: AsyncSession, phone: str, since: datetime) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(ServiceRequest)
        .where(ServiceRequest.contact_phone == phone, ServiceRequest.created_at > since)
    )
    return int(rows.scalar_one())


async def recipients(session: AsyncSession, request_id: UUID) -> list[RequestRecipient]:
    rows = await session.execute(
        select(RequestRecipient)
        .where(RequestRecipient.request_id == request_id)
        .order_by(RequestRecipient.rank)
    )
    return list(rows.scalars())


async def recipient(
    session: AsyncSession, *, request_id: UUID, business_id: UUID, lock: bool = False
) -> RequestRecipient | None:
    query = select(RequestRecipient).where(
        RequestRecipient.request_id == request_id, RequestRecipient.business_id == business_id
    )
    if lock:
        query = query.with_for_update()
    return (await session.execute(query)).scalar_one_or_none()


async def shop_inbox(
    session: AsyncSession,
    *,
    business_id: UUID,
    status: str | None,
    before: UUID | None,
    limit: int,
) -> list[tuple[RequestRecipient, ServiceRequest]]:
    query = (
        select(RequestRecipient, ServiceRequest)
        .join(ServiceRequest, ServiceRequest.id == RequestRecipient.request_id)
        .where(RequestRecipient.business_id == business_id)
    )
    if status:
        query = query.where(RequestRecipient.status == status)
    if before:
        query = query.where(RequestRecipient.id < before)
    rows = await session.execute(query.order_by(RequestRecipient.id.desc()).limit(limit))
    return [(r[0], r[1]) for r in rows.all()]


async def recent_load(
    session: AsyncSession, business_ids: list[UUID], since: datetime
) -> dict[UUID, int]:
    rows = await session.execute(
        select(RequestRecipient.business_id, func.count())
        .where(RequestRecipient.business_id.in_(business_ids), RequestRecipient.created_at > since)
        .group_by(RequestRecipient.business_id)
    )
    return {r[0]: int(r[1]) for r in rows.all()}


async def settings(session: AsyncSession, business_id: UUID) -> ShopRequestSettings | None:
    rows = await session.execute(
        select(ShopRequestSettings).where(ShopRequestSettings.business_id == business_id)
    )
    return rows.scalar_one_or_none()


async def paused_shops(session: AsyncSession, business_ids: list[UUID]) -> set[UUID]:
    rows = await session.execute(
        select(ShopRequestSettings.business_id).where(
            ShopRequestSettings.business_id.in_(business_ids),
            ShopRequestSettings.accepting.is_(False),
        )
    )
    return set(rows.scalars())


async def guest_session(session: AsyncSession, token_hash: bytes) -> GuestSession | None:
    rows = await session.execute(select(GuestSession).where(GuestSession.token_hash == token_hash))
    return rows.scalar_one_or_none()


async def claim(session: AsyncSession, *, guest_ref: str, user_ref: str, user_id: UUID) -> int:
    result = await session.execute(
        update(ServiceRequest)
        .where(ServiceRequest.customer_ref == guest_ref)
        .values(customer_ref=user_ref, requester_user_id=user_id)
    )
    await session.execute(
        update(RequestRecipient)
        .where(RequestRecipient.customer_ref == guest_ref)
        .values(customer_ref=user_ref)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def expire_due(session: AsyncSession, now: datetime) -> int:
    result = await session.execute(
        update(ServiceRequest)
        .where(
            ServiceRequest.status.in_(("open", "matched", "unmatched")),
            ServiceRequest.expires_at <= now,
        )
        .values(status="expired")
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def anonymise_guests_before(session: AsyncSession, cutoff: datetime) -> int:
    result = await session.execute(
        update(ServiceRequest)
        .where(
            ServiceRequest.requester_user_id.is_(None),
            ServiceRequest.created_at < cutoff,
            ServiceRequest.contact_phone.is_not(None),
        )
        .values(contact_phone=None, description="[removed by retention]", lat=None, lng=None)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def purge_guest_sessions(session: AsyncSession, now: datetime) -> None:
    await session.execute(delete(GuestSession).where(GuestSession.expires_at <= now))


async def walk_ins_since(session: AsyncSession, business_id: UUID, since: datetime) -> int:
    rows = await session.execute(
        select(func.count())
        .select_from(ServiceRequest)
        .where(
            ServiceRequest.created_by_business_id == business_id,
            ServiceRequest.created_at > since,
        )
    )
    return int(rows.scalar_one())


async def matched_since(session: AsyncSession, since: datetime) -> int:
    """Requests that reached at least one shop (the denominator of the quote metrics)."""
    rows = await session.execute(
        select(func.count())
        .select_from(ServiceRequest)
        .where(
            ServiceRequest.created_at >= since,
            ServiceRequest.recipient_count > 0,
            ServiceRequest.created_by_business_id.is_(None),
        )
    )
    return int(rows.scalar_one())


async def new_for_shop(session: AsyncSession, business_id: UUID) -> int:
    """Open requests this shop was sent and has not answered yet."""
    rows = await session.execute(
        select(func.count())
        .select_from(RequestRecipient)
        .join(ServiceRequest, ServiceRequest.id == RequestRecipient.request_id)
        .where(
            RequestRecipient.business_id == business_id,
            RequestRecipient.status.in_(("notified", "viewed")),
            ServiceRequest.status == "matched",
        )
    )
    return int(rows.scalar_one())


async def waiting_mine(
    session: AsyncSession, customer_ref: str, *, now: datetime, limit: int
) -> tuple[list[ServiceRequest], int]:
    """Requests still waiting for a decision (not approved, cancelled or expired), newest first."""
    where = (
        ServiceRequest.customer_ref == customer_ref,
        ServiceRequest.status.in_(("open", "matched", "unmatched")),
        ServiceRequest.expires_at > now,
    )
    rows = await session.execute(
        select(ServiceRequest).where(*where).order_by(ServiceRequest.id.desc()).limit(limit)
    )
    total = await session.execute(select(func.count()).select_from(ServiceRequest).where(*where))
    return list(rows.scalars()), int(total.scalar_one())
