"""Requests public facade (S4-03, S4-04): create, fan out, answer, merge, expire.

Callers set the RLS context: `set_customer_ref` for the customer side, business context for the
shop side. Functions that must act across tenants use `system_context` themselves."""

import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, NotFound, TooManyRequests, Unauthorized
from app.core.public_code import new_public_code
from app.core.security import Hasher
from app.db.locks import lock_request
from app.db.outbox import enqueue
from app.db.rls import set_customer_ref, set_rls_context, system_context
from app.db.uuid7 import uuid7
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.geo import service as geo
from app.modules.media import service as media
from app.modules.requests import repo
from app.modules.requests.models import (
    DECLINE_REASONS,
    GuestSession,
    RequestRecipient,
    ServiceRequest,
    ShopRequestSettings,
)
from app.modules.requests.service.faults import faults_for

CREATED = "request.created"
MATCHED = "request.matched"
RECIPIENT_ADDED = "request.recipient_added"
SHOP_INTERESTED = "request.shop_interested"
CANCELLED = "request.cancelled"
CLOSED = ("cancelled", "expired")
# A request that stopped taking answers: closed, or settled by an approved quote.
NOT_ANSWERABLE = (*CLOSED, "approved")
# How much nearer a shop is treated as being, per verification tier (metres).
TIER_BONUS_M = {"none": 0, "basic": 500, "verified": 2000, "trusted": 3000}
GUEST_RETENTION = timedelta(days=365)


@dataclass(frozen=True)
class RequestsContext:
    settings: Settings
    hasher: Hasher
    media: media.MediaContext


@dataclass(frozen=True)
class Customer:
    ref: str
    phone: str
    user_id: UUID | None = None


@dataclass(frozen=True)
class NewRequest:
    category_id: UUID
    district_id: UUID
    description: str
    fault_code: str | None
    urgency: str
    lat: float | None
    lng: float | None
    share_phone: bool
    photo_media_ids: list[UUID]
    lang: str


def user_ref(user_id: UUID) -> str:
    return f"u:{user_id}"


def guest_ref(ctx: RequestsContext, phone: str) -> str:
    return f"g:{ctx.hasher.digest('guest', phone).hex()}"


# --- guests ----------------------------------------------------------------------------------


async def start_guest_session(
    session: AsyncSession, ctx: RequestsContext, *, phone: str, now: datetime
) -> tuple[str, int]:
    """`phone` must already be proven by OTP."""
    token = secrets.token_urlsafe(32)
    ttl = ctx.settings.guest_session_ttl_seconds
    session.add(
        GuestSession(
            id=uuid7(),
            token_hash=ctx.hasher.digest("guest-token", token),
            phone_e164=phone,
            customer_ref=guest_ref(ctx, phone),
            expires_at=now + timedelta(seconds=ttl),
        )
    )
    await session.flush()
    return token, ttl


async def guest_from_token(
    session: AsyncSession, ctx: RequestsContext, *, token: str, now: datetime
) -> Customer:
    found = await repo.guest_session(session, ctx.hasher.digest("guest-token", token))
    if found is None or found.expires_at <= now:
        raise Unauthorized("guest.session_expired")
    return Customer(found.customer_ref, found.phone_e164)


async def claim_guest_requests(
    session: AsyncSession, ctx: RequestsContext, *, user_id: UUID, phone: str
) -> int:
    """Attach what was asked as a guest to the account that owns the same verified phone."""
    async with system_context(session):
        return await repo.claim(
            session,
            guest_ref=guest_ref(ctx, phone),
            user_ref=user_ref(user_id),
            user_id=user_id,
        )


# --- creating --------------------------------------------------------------------------------


async def _category_slug(session: AsyncSession, category_id: UUID) -> str:
    category = (await catalog.require_active(session, [category_id]))[0]
    if category.kind != "device":
        raise AppError("request.category_invalid", status=422, title="Not a repairable device")
    return category.slug


async def create(
    session: AsyncSession,
    ctx: RequestsContext,
    *,
    customer: Customer,
    data: NewRequest,
    now: datetime,
) -> ServiceRequest:
    slug = await _category_slug(session, data.category_id)
    if data.fault_code and data.fault_code not in faults_for(slug):
        raise AppError("request.fault_invalid", status=422, title="Unknown fault for this device")
    district = await geo.get_area(session, data.district_id)
    if district is None or district.level != "district":
        raise AppError("request.district_invalid", status=422, title="Choose a district")
    if len(set(data.photo_media_ids)) != len(data.photo_media_ids):
        raise AppError("media.not_usable", status=422, title="Photo repeated")
    await media.ready_request_photos(
        session,
        data.photo_media_ids,
        user_id=customer.user_id,
        guest_ref=None if customer.user_id else customer.ref,
    )
    async with system_context(session):
        recent = await repo.count_for_phone_since(session, customer.phone, now - timedelta(days=1))
    if recent >= ctx.settings.request_daily_limit:
        raise TooManyRequests("request.daily_limit", retry_after=3600)

    await set_customer_ref(session, customer.ref)
    request = ServiceRequest(
        id=uuid7(),
        public_code=new_public_code(),
        customer_ref=customer.ref,
        requester_user_id=customer.user_id,
        contact_phone=customer.phone,
        category_id=data.category_id,
        fault_code=data.fault_code,
        description=data.description,
        lang=data.lang,
        district_id=data.district_id,
        lat=data.lat,
        lng=data.lng,
        urgency=data.urgency,
        status="open",
        share_phone=data.share_phone,
        photo_media_ids=data.photo_media_ids,
        recipient_count=0,
        expires_at=now + timedelta(days=ctx.settings.request_ttl_days),
        terms_accepted_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(request)
    await session.flush()
    await enqueue(session, CREATED, {"request_id": str(request.id)})
    return request


# --- fan-out (worker) ------------------------------------------------------------------------


async def _nearby_districts(session: AsyncSession, district_id: UUID) -> list[UUID]:
    """Every area in the other districts of the same province: the fallback when a district
    has too few shops (district centroids are not loaded yet)."""
    district = await geo.get_area(session, district_id)
    if district is None or district.parent_id is None:
        return []
    return await geo.area_ids_within(session, district.parent_id)


async def fan_out(
    session: AsyncSession, ctx: RequestsContext, *, request_id: UUID, now: datetime
) -> None:
    """Choose shops for a new request. Idempotent: only an `open` request is matched."""
    size = ctx.settings.request_fanout_size
    async with system_context(session):
        request = await repo.get(session, request_id, lock=True)
        if request is None or request.status != "open":
            return
        ids = [request.category_id]
        categories = list(
            dict.fromkeys(
                await catalog.with_ancestors(session, ids)
                + await catalog.with_descendants(session, request.category_id)
            )
        )
        point = (
            (request.lat, request.lng)
            if request.lat is not None and request.lng is not None
            else None
        )

        async def eligible(area_ids: list[UUID]) -> list[businesses.RequestCandidate]:
            found = await businesses.request_candidates(
                session,
                category_ids=categories,
                area_ids=area_ids,
                point=point,
                radius_m=ctx.settings.request_radius_m,
                limit=size * 10,
            )
            paused = await repo.paused_shops(session, [c.business_id for c in found])
            out = []
            for candidate in found:
                if candidate.business_id in paused:
                    continue
                if request.requester_user_id:
                    await set_rls_context(session, user_id=request.requester_user_id)
                    own = await businesses.get_membership(
                        session,
                        user_id=request.requester_user_id,
                        business_id=candidate.business_id,
                    )
                    if own:
                        continue
                out.append(candidate)
            load = await repo.recent_load(
                session, [c.business_id for c in out], now - timedelta(days=1)
            )
            # Nearer and better verified first; among equals, whoever got fewer today.
            return sorted(
                out,
                key=lambda c: (
                    (c.distance_m if c.distance_m is not None else ctx.settings.request_radius_m)
                    - TIER_BONUS_M.get(c.verification_tier, 0),
                    load.get(c.business_id, 0),
                    str(c.business_id),
                ),
            )

        chosen = await eligible(await geo.area_ids_within(session, request.district_id))
        if len(chosen) < size:
            seen = {c.business_id for c in chosen}
            wider = await _nearby_districts(session, request.district_id)
            chosen += [c for c in await eligible(wider) if c.business_id not in seen]

        for rank, candidate in enumerate(chosen[:size], start=1):
            session.add(
                RequestRecipient(
                    id=uuid7(),
                    request_id=request.id,
                    business_id=candidate.business_id,
                    customer_ref=request.customer_ref,
                    rank=rank,
                    distance_m=candidate.distance_m,
                    status="notified",
                    created_at=now,
                    updated_at=now,
                )
            )
            await enqueue(
                session,
                RECIPIENT_ADDED,
                {"request_id": str(request.id), "business_id": str(candidate.business_id)},
            )
        request.recipient_count = len(chosen[:size])
        request.status = "matched" if chosen else "unmatched"
        await enqueue(session, MATCHED, {"request_id": str(request.id)})


# --- customer side ---------------------------------------------------------------------------


def track_token_for(ctx: RequestsContext, public_code: str, request_id: UUID) -> str:
    return f"{public_code}-{ctx.hasher.digest('track', str(request_id)).hex()[:32]}"


def track_token(ctx: RequestsContext, request: ServiceRequest) -> str:
    return track_token_for(ctx, request.public_code, request.id)


async def by_track_token(
    session: AsyncSession, ctx: RequestsContext, *, token: str
) -> ServiceRequest:
    """Resolve a tracking link and switch the RLS context to its owner."""
    code, _, signature = token.partition("-")
    async with system_context(session):
        request = await repo.by_code(session, code)
    if request is None or not hmac.compare_digest(
        signature.encode(), ctx.hasher.digest("track", str(request.id)).hex()[:32].encode()
    ):
        raise NotFound("request.not_found")
    await set_customer_ref(session, request.customer_ref)
    return request


async def my_requests(
    session: AsyncSession, *, customer_ref: str, before: UUID | None, limit: int
) -> list[ServiceRequest]:
    return await repo.mine(session, customer_ref, before=before, limit=limit)


async def waiting_requests(
    session: AsyncSession, *, customer_ref: str, now: datetime, limit: int
) -> tuple[list[ServiceRequest], int]:
    return await repo.waiting_mine(session, customer_ref, now=now, limit=limit)


async def my_request(
    session: AsyncSession, *, customer_ref: str, request_id: UUID
) -> ServiceRequest:
    request = await repo.get(session, request_id)
    if request is None or request.customer_ref != customer_ref:
        raise NotFound("request.not_found")
    return request


async def recipients_of(session: AsyncSession, request_id: UUID) -> list[RequestRecipient]:
    return await repo.recipients(session, request_id)


async def cancel(session: AsyncSession, request: ServiceRequest) -> None:
    await lock_request(session, request.id)  # an approval may be in flight
    await session.refresh(request)
    if request.status == "expired":
        raise AppError("request.closed", status=409, title="Request already closed")
    if request.status == "approved":
        raise AppError(
            "request.has_approved_quote", status=409, title="A quote was already approved"
        )
    if request.status != "cancelled":
        request.status = "cancelled"
        await session.flush()
        await enqueue(session, CANCELLED, {"request_id": str(request.id)})


# --- shop side -------------------------------------------------------------------------------


async def shop_inbox(
    session: AsyncSession,
    *,
    business_id: UUID,
    status: str | None,
    before: UUID | None,
    limit: int,
) -> list[tuple[RequestRecipient, ServiceRequest]]:
    return await repo.shop_inbox(
        session, business_id=business_id, status=status, before=before, limit=limit
    )


async def shop_request(
    session: AsyncSession, *, business_id: UUID, request_id: UUID, now: datetime
) -> tuple[RequestRecipient, ServiceRequest]:
    """Open one request; the first look is recorded."""
    recipient = await repo.recipient(
        session, request_id=request_id, business_id=business_id, lock=True
    )
    request = await repo.get(session, request_id) if recipient else None
    if recipient is None or request is None:
        raise NotFound("request.not_found")
    if recipient.viewed_at is None:
        recipient.viewed_at = now
        if recipient.status == "notified":
            recipient.status = "viewed"
        await session.flush()
    return recipient, request


async def respond(
    session: AsyncSession,
    *,
    business_id: UUID,
    request_id: UUID,
    interested: bool,
    reason: str | None,
    now: datetime,
) -> tuple[RequestRecipient, ServiceRequest]:
    recipient, request = await shop_request(
        session, business_id=business_id, request_id=request_id, now=now
    )
    if request.status in NOT_ANSWERABLE:
        raise AppError("request.closed", status=409, title="This request is no longer open")
    if reason is not None and reason not in DECLINE_REASONS:
        raise AppError("validation.failed", status=422, title="Unknown reason")
    status = "interested" if interested else "declined"
    if recipient.status != status:
        recipient.status = status
        recipient.responded_at = now
        recipient.decline_reason = None if interested else reason
        await session.flush()
        if interested:
            await enqueue(
                session,
                SHOP_INTERESTED,
                {"request_id": str(request_id), "business_id": str(business_id)},
            )
    return recipient, request


def phone_visible_to_shop(recipient: RequestRecipient, request: ServiceRequest) -> str | None:
    """Only with the customer's permission, and only to a shop that said it can help."""
    if (
        request.share_phone
        and recipient.status in ("interested", "selected")
        and request.status not in CLOSED
    ):
        return request.contact_phone
    return None


async def accepting(session: AsyncSession, *, business_id: UUID) -> bool:
    row = await repo.settings(session, business_id)
    return row is None or row.accepting


async def set_accepting(session: AsyncSession, *, business_id: UUID, value: bool) -> None:
    row = await repo.settings(session, business_id)
    if row is None:
        session.add(ShopRequestSettings(business_id=business_id, accepting=value))
    else:
        row.accepting = value
    await session.flush()


# --- facts for other modules (quotes) ---------------------------------------------------------


@dataclass(frozen=True)
class RequestFacts:
    """What the quotes module may know about a request, without importing its models."""

    id: UUID
    public_code: str
    customer_ref: str
    requester_user_id: UUID | None
    contact_phone: str | None
    status: str
    category_id: UUID
    district_id: UUID
    fault_code: str | None
    lang: str
    created_at: datetime
    expires_at: datetime
    created_by_business_id: UUID | None


@dataclass(frozen=True)
class RecipientFacts:
    status: str
    distance_m: int | None


def _facts(r: ServiceRequest) -> RequestFacts:
    return RequestFacts(
        id=r.id,
        public_code=r.public_code,
        customer_ref=r.customer_ref,
        requester_user_id=r.requester_user_id,
        contact_phone=r.contact_phone,
        status=r.status,
        category_id=r.category_id,
        district_id=r.district_id,
        fault_code=r.fault_code,
        lang=r.lang,
        created_at=r.created_at,
        expires_at=r.expires_at,
        created_by_business_id=r.created_by_business_id,
    )


async def facts(
    session: AsyncSession, request_id: UUID, *, lock: bool = False
) -> RequestFacts | None:
    """Under the caller's RLS context (a shop sees what it was sent, a customer their own)."""
    found = await repo.get(session, request_id, lock=lock)
    return _facts(found) if found else None


async def facts_as_system(session: AsyncSession, request_id: UUID) -> RequestFacts | None:
    async with system_context(session):
        found = await repo.get(session, request_id)
    return _facts(found) if found else None


async def shop_facts(
    session: AsyncSession, *, business_id: UUID, request_id: UUID
) -> tuple[RequestFacts, RecipientFacts]:
    """The request as a recipient shop; anyone else gets the same 404 as for a missing id."""
    recipient = await repo.recipient(session, request_id=request_id, business_id=business_id)
    request = await repo.get(session, request_id) if recipient else None
    if recipient is None or request is None:
        raise NotFound("request.not_found")
    return _facts(request), RecipientFacts(recipient.status, recipient.distance_m)


async def distances_for(session: AsyncSession, request_id: UUID) -> dict[UUID, int | None]:
    """Distance from the request to each recipient shop (for the compare view)."""
    return {r.business_id: r.distance_m for r in await repo.recipients(session, request_id)}


async def mark_approved(
    session: AsyncSession, *, request_id: UUID, business_id: UUID, now: datetime
) -> None:
    """A quote of `business_id` was approved. Caller holds the system context."""
    request = await repo.get(session, request_id, lock=True)
    if request is None:
        raise NotFound("request.not_found")
    request.status = "approved"
    request.updated_at = now
    recipient = await repo.recipient(session, request_id=request_id, business_id=business_id)
    if recipient is not None:
        recipient.status = "selected"
        recipient.responded_at = recipient.responded_at or now
    await session.flush()


async def create_walk_in(
    session: AsyncSession,
    ctx: RequestsContext,
    *,
    business_id: UUID,
    customer_ref: str,
    customer_user_id: UUID | None,
    phone: str,
    data: NewRequest,
    now: datetime,
) -> ServiceRequest:
    """A shop opens a request for a customer standing at its counter (S5-05). Only this shop
    receives it; nothing is sent to the customer unless they opted in themselves, and they
    approve with their own phone (OTP) like any guest."""
    slug = await _category_slug(session, data.category_id)
    if data.fault_code and data.fault_code not in faults_for(slug):
        raise AppError("request.fault_invalid", status=422, title="Unknown fault for this device")
    district = await geo.get_area(session, data.district_id)
    if district is None or district.level != "district":
        raise AppError("request.district_invalid", status=422, title="Choose a district")
    async with system_context(session):
        if await repo.walk_ins_since(session, business_id, now - timedelta(days=1)) >= (
            ctx.settings.walk_in_daily_limit
        ):
            raise TooManyRequests("request.walk_in_daily_limit", retry_after=3600)
        recent = await repo.count_for_phone_since(session, phone, now - timedelta(days=1))
        if recent >= ctx.settings.request_daily_limit:
            raise TooManyRequests("request.daily_limit", retry_after=3600)
        request = ServiceRequest(
            id=uuid7(),
            public_code=new_public_code(),
            customer_ref=customer_ref,
            requester_user_id=customer_user_id,
            contact_phone=phone,
            category_id=data.category_id,
            fault_code=data.fault_code,
            description=data.description,
            lang=data.lang,
            district_id=data.district_id,
            lat=None,
            lng=None,
            urgency=data.urgency,
            status="matched",
            share_phone=True,  # the shop was given the number in person
            photo_media_ids=[],
            recipient_count=1,
            expires_at=now + timedelta(days=ctx.settings.request_ttl_days),
            terms_accepted_at=now,
            created_by_business_id=business_id,
            created_at=now,
            updated_at=now,
        )
        session.add(request)
        await session.flush()
        session.add(
            RequestRecipient(
                id=uuid7(),
                request_id=request.id,
                business_id=business_id,
                customer_ref=customer_ref,
                rank=1,
                distance_m=None,
                status="interested",
                responded_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        await session.flush()
    return request


async def matched_count_since(session: AsyncSession, *, since: datetime) -> int:
    async with system_context(session):
        return await repo.matched_since(session, since)


# --- workers ---------------------------------------------------------------------------------


async def load_for_worker(session: AsyncSession, request_id: UUID) -> ServiceRequest | None:
    async with system_context(session):
        return await repo.get(session, request_id)


async def sweep(session: AsyncSession, *, now: datetime) -> tuple[int, int]:
    """Expire old requests and anonymise stale guest data (data-model §7)."""
    async with system_context(session):
        await repo.purge_guest_sessions(session, now)
        return (
            await repo.expire_due(session, now),
            await repo.anonymise_guests_before(session, now - GUEST_RETENTION),
        )


__all__ = [
    "CANCELLED",
    "CREATED",
    "MATCHED",
    "NOT_ANSWERABLE",
    "RECIPIENT_ADDED",
    "SHOP_INTERESTED",
    "Customer",
    "NewRequest",
    "RecipientFacts",
    "RequestFacts",
    "RequestsContext",
    "accepting",
    "by_track_token",
    "cancel",
    "claim_guest_requests",
    "create",
    "create_walk_in",
    "distances_for",
    "facts",
    "facts_as_system",
    "fan_out",
    "faults_for",
    "guest_from_token",
    "guest_ref",
    "load_for_worker",
    "mark_approved",
    "matched_count_since",
    "my_request",
    "my_requests",
    "phone_visible_to_shop",
    "recipients_of",
    "respond",
    "set_accepting",
    "shop_facts",
    "shop_inbox",
    "shop_request",
    "start_guest_session",
    "sweep",
    "track_token",
    "track_token_for",
    "user_ref",
]


async def new_for_shop(session: AsyncSession, business_id: UUID) -> int:
    return await repo.new_for_shop(session, business_id)


async def genuine_enquiries(
    session: AsyncSession,
    *,
    business_id: UUID,
    exclude_refs: set[str],
    since: datetime | None = None,
    until: datetime | None = None,
) -> int:
    """Distinct customers whose request reached this shop (the Rekebo Proof count, S13).

    Walk-ins a shop typed in itself and requests from its own members do not count, and one
    customer counts once. Needs the RLS system context."""
    stmt = (
        select(func.count(distinct(RequestRecipient.customer_ref)))
        .join(ServiceRequest, ServiceRequest.id == RequestRecipient.request_id)
        .where(
            RequestRecipient.business_id == business_id,
            ServiceRequest.created_by_business_id.is_(None),
            RequestRecipient.customer_ref.not_in(exclude_refs),
        )
    )
    if since:
        stmt = stmt.where(RequestRecipient.created_at >= since)
    if until:
        stmt = stmt.where(RequestRecipient.created_at < until)
    return int((await session.execute(stmt)).scalar_one())
