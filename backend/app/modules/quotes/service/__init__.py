"""Quotes public facade (S5-01 … S5-06).

Callers set the RLS context (`require_membership` for a shop, `set_customer_ref` for a customer);
functions that must write across tenants (approval closes other shops' quotes) use
`system_context` themselves, but only after the caller's own view of the quote was loaded under
RLS, so a customer can never reach a quote that is not theirs.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, NotFound
from app.core.preconditions import require_match
from app.core.public_code import new_public_code
from app.db.locks import lock_request
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.billing import service as billing
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.quotes import repo
from app.modules.quotes.models import Quote, QuoteLine, QuoteSnapshot
from app.modules.quotes.service import pure
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets

SENT = "quote.sent"
APPROVED = "quote.approved"
DECLINED = "quote.declined"
NOT_CHOSEN = "quote.not_chosen"
EXPIRED = "quote.expired"
KIGALI = ZoneInfo("Africa/Kigali")
EDITABLE = ("draft",)
# What the customer no longer needs to see.
HIDDEN_FROM_CUSTOMER = ("draft", "withdrawn", "superseded")
REVISABLE = ("sent", "declined", "expired", "not_chosen", "withdrawn")


@dataclass(frozen=True)
class QuotesContext:
    settings: Settings
    requests: requests.RequestsContext


@dataclass(frozen=True)
class LineData:
    kind: str
    description: str
    part_grade: str | None
    quantity: int
    unit_amount: int
    catalog_item_id: UUID | None = None


@dataclass(frozen=True)
class DraftData:
    lines: list[LineData]
    warranty_days: int
    turnaround_hours: int
    valid_days: int
    note: str | None


def etag_of(q: Quote) -> str:
    """Bare tag. Drafts change with every edit (revision); once sent the content never changes,
    so the tag is its hash: what the customer saw is exactly what they approve."""
    return f"r{q.revision}" if q.content_hash is None else f"h{q.content_hash.hex()[:24]}"


def _lines(quote: Quote, data: DraftData, now: datetime) -> list[QuoteLine]:
    return [
        QuoteLine(
            id=uuid7(),
            quote_id=quote.id,
            business_id=quote.business_id,
            position=i,
            kind=line.kind,
            description=line.description,
            part_grade=line.part_grade,
            quantity=line.quantity,
            unit_amount=line.unit_amount,
            amount=line.quantity * line.unit_amount,
            catalog_item_id=line.catalog_item_id,
            created_at=now,
            updated_at=now,
        )
        for i, line in enumerate(data.lines, start=1)
    ]


async def _check_data(session: AsyncSession, business_id: UUID, data: DraftData) -> int:
    total = sum(line.quantity * line.unit_amount for line in data.lines)
    if total <= 0:
        raise AppError(
            "quote.total_required",
            status=422,
            title="A quote needs a price",
            extra={"errors": [{"field": "lines", "code": "quote.total_required"}]},
        )
    if total > 50_000_000:
        raise AppError("quote.total_too_large", status=422, title="Total is too large")
    for line in data.lines:
        if line.catalog_item_id is not None:
            try:
                await catalog.get_item(
                    session, business_id=business_id, item_id=line.catalog_item_id
                )
            except NotFound as exc:
                raise AppError(
                    "quote.line_item_invalid", status=422, title="Unknown catalogue item"
                ) from exc
    return total


def _open_request(facts: requests.RequestFacts, now: datetime) -> None:
    if facts.status == "approved":
        raise AppError("quote.request_already_approved", status=409, title="Already approved")
    if facts.status != "matched" or facts.expires_at <= now:
        raise AppError("quote.request_closed", status=409, title="The request is closed")


async def _require_active_shop(session: AsyncSession, business_id: UUID) -> Any:
    shop = await businesses.get_business(session, business_id)
    if shop.status != "active":
        raise AppError("quote.shop_inactive", status=403, title="This shop cannot send quotes")
    return shop


async def _load_shop_quote(
    session: AsyncSession, *, business_id: UUID, quote_id: UUID, lock: bool = False
) -> Quote:
    quote = await repo.get(session, quote_id, lock=lock)
    if quote is None or quote.business_id != business_id:
        raise NotFound("quote.not_found")
    return quote


# --- shop: build, send, withdraw, revise -------------------------------------------------------


async def create_draft(
    session: AsyncSession,
    *,
    business_id: UUID,
    user_id: UUID,
    request_id: UUID,
    data: DraftData,
    now: datetime,
    walk_in: bool = False,
    supersedes_id: UUID | None = None,
) -> tuple[Quote, list[QuoteLine]]:
    await _require_active_shop(session, business_id)
    facts, _ = await requests.shop_facts(session, business_id=business_id, request_id=request_id)
    _open_request(facts, now)
    existing = await repo.live_for_shop(
        session, request_id=request_id, business_id=business_id, status="draft"
    )
    if existing is not None:
        raise AppError(
            "quote.draft_exists",
            status=409,
            title="Finish or discard the draft you already have",
            extra={"quote_id": str(existing.id)},
        )
    total = await _check_data(session, business_id, data)
    quote = Quote(
        id=uuid7(),
        public_code=new_public_code(),
        request_id=request_id,
        business_id=business_id,
        customer_ref=facts.customer_ref,
        status="draft",
        revision=1,
        currency="RWF",
        total_amount=total,
        warranty_days=data.warranty_days,
        turnaround_hours=data.turnaround_hours,
        valid_days=data.valid_days,
        note=data.note,
        lang=facts.lang,
        walk_in=walk_in,
        supersedes_id=supersedes_id,
        created_by_user_id=user_id,
        created_at=now,
        updated_at=now,
    )
    session.add(quote)
    await session.flush()
    lines = _lines(quote, data, now)
    await repo.replace_lines(session, quote, lines)
    return quote, lines


async def update_draft(
    session: AsyncSession,
    *,
    business_id: UUID,
    quote_id: UUID,
    data: DraftData,
    if_match: str | None,
    now: datetime,
) -> tuple[Quote, list[QuoteLine]]:
    quote = await _load_shop_quote(session, business_id=business_id, quote_id=quote_id, lock=True)
    if quote.status not in EDITABLE:
        raise AppError(
            "quote.not_editable",
            status=409,
            title="A sent quote cannot be edited; revise it instead",
        )
    require_match(if_match, etag_of(quote))
    total = await _check_data(session, business_id, data)
    quote.total_amount = total
    quote.warranty_days = data.warranty_days
    quote.turnaround_hours = data.turnaround_hours
    quote.valid_days = data.valid_days
    quote.note = data.note
    quote.revision += 1
    quote.updated_at = now
    lines = _lines(quote, data, now)
    await repo.replace_lines(session, quote, lines)
    return quote, lines


def _month_start(now: datetime) -> datetime:
    local = now.astimezone(KIGALI)
    return local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _content(quote: Quote, lines: list[QuoteLine]) -> dict[str, Any]:
    content: dict[str, Any] = pure.jsonable(
        {
            "quote_id": quote.id,
            "public_code": quote.public_code,
            "request_id": quote.request_id,
            "business_id": quote.business_id,
            "revision": quote.revision,
            "currency": quote.currency,
            "total_amount": quote.total_amount,
            "warranty_days": quote.warranty_days,
            "turnaround_hours": quote.turnaround_hours,
            "valid_days": quote.valid_days,
            "note": quote.note,
            "lang": quote.lang,
            "walk_in": quote.walk_in,
            "lines": [
                {
                    "position": line.position,
                    "kind": line.kind,
                    "description": line.description,
                    "part_grade": line.part_grade,
                    "quantity": line.quantity,
                    "unit_amount": line.unit_amount,
                    "amount": line.amount,
                    "catalog_item_id": line.catalog_item_id,
                }
                for line in lines
            ],
        }
    )
    return content


async def send(
    session: AsyncSession,
    *,
    business_id: UUID,
    quote_id: UUID,
    if_match: str | None,
    now: datetime,
) -> tuple[Quote, list[QuoteLine]]:
    seen = await _load_shop_quote(session, business_id=business_id, quote_id=quote_id)
    await lock_request(session, seen.request_id)  # not while a customer is deciding
    quote = await _load_shop_quote(session, business_id=business_id, quote_id=quote_id, lock=True)
    if quote.status == "sent":  # a retry after the answer was lost
        require_match(if_match, etag_of(quote))
        return quote, (await repo.lines(session, [quote.id]))[quote.id]
    if quote.status != "draft":
        raise AppError("quote.not_editable", status=409, title="Only a draft can be sent")
    require_match(if_match, etag_of(quote))
    shop = await _require_active_shop(session, business_id)
    facts, _ = await requests.shop_facts(
        session, business_id=business_id, request_id=quote.request_id
    )
    _open_request(facts, now)
    await billing.require_below(
        session,
        plan_id=shop.plan_id,
        capability="quotes.monthly_limit",
        current=await repo.count_sent_since(session, business_id, _month_start(now)),
    )
    previous = await repo.live_for_shop(
        session, request_id=quote.request_id, business_id=business_id, status="sent"
    )
    if previous is not None:  # a revision replaces the live quote the moment it is sent
        previous.status = "superseded"
        previous.decided_at = now
        await session.flush()
    lines = (await repo.lines(session, [quote.id]))[quote.id]
    quote.status = "sent"
    quote.sent_at = now
    quote.valid_until = now + timedelta(days=quote.valid_days)
    quote.sent_after_seconds = max(0, int((now - facts.created_at).total_seconds()))
    quote.content_hash = pure.sha256(_content(quote, lines))
    quote.updated_at = now
    await session.flush()
    await enqueue(session, SENT, {"quote_id": str(quote.id)})
    return quote, lines


async def withdraw(
    session: AsyncSession,
    *,
    business_id: UUID,
    quote_id: UUID,
    if_match: str | None,
    now: datetime,
) -> Quote:
    quote = await _load_shop_quote(session, business_id=business_id, quote_id=quote_id, lock=True)
    if quote.status == "withdrawn":
        return quote
    if quote.status not in ("draft", "sent"):
        raise AppError("quote.not_open", status=409, title="This quote can no longer be withdrawn")
    require_match(if_match, etag_of(quote))
    quote.status = "withdrawn"
    quote.decided_at = now
    quote.updated_at = now
    await session.flush()
    return quote


async def revise(
    session: AsyncSession, *, business_id: UUID, user_id: UUID, quote_id: UUID, now: datetime
) -> tuple[Quote, list[QuoteLine]]:
    """Start a new draft from an earlier quote (same lines). The old one is superseded only when
    the new one is sent, so the customer never loses a quote they may be about to approve."""
    old = await _load_shop_quote(session, business_id=business_id, quote_id=quote_id)
    if old.status not in REVISABLE:
        raise AppError("quote.not_revisable", status=409, title="This quote cannot be revised")
    lines = (await repo.lines(session, [old.id]))[old.id]
    data = DraftData(
        lines=[
            LineData(
                kind=line.kind,
                description=line.description,
                part_grade=line.part_grade,
                quantity=line.quantity,
                unit_amount=line.unit_amount,
                catalog_item_id=line.catalog_item_id,
            )
            for line in lines
        ],
        warranty_days=old.warranty_days,
        turnaround_hours=old.turnaround_hours,
        valid_days=old.valid_days,
        note=old.note,
    )
    return await create_draft(
        session,
        business_id=business_id,
        user_id=user_id,
        request_id=old.request_id,
        data=data,
        now=now,
        walk_in=old.walk_in,
        supersedes_id=old.id,
    )


async def shop_quote(
    session: AsyncSession, *, business_id: UUID, quote_id: UUID
) -> tuple[Quote, list[QuoteLine]]:
    quote = await _load_shop_quote(session, business_id=business_id, quote_id=quote_id)
    return quote, (await repo.lines(session, [quote.id]))[quote.id]


async def shop_quotes(
    session: AsyncSession,
    *,
    business_id: UUID,
    status: str | None,
    request_id: UUID | None,
    before: UUID | None,
    limit: int,
) -> list[Quote]:
    return await repo.shop_page(
        session,
        business_id=business_id,
        status=status,
        request_id=request_id,
        before=before,
        limit=limit,
    )


async def suggestions(
    session: AsyncSession, *, business_id: UUID, request_id: UUID, now: datetime
) -> list[dict[str, Any]]:
    """Lines from the shop's own catalogue that fit the request's device (S5-03 templates)."""
    facts, _ = await requests.shop_facts(session, business_id=business_id, request_id=request_id)
    categories = list(
        dict.fromkeys(
            await catalog.with_ancestors(session, [facts.category_id])
            + await catalog.with_descendants(session, facts.category_id)
        )
    )
    found: dict[UUID, Any] = {}
    for category_id in categories:
        items, _more = await catalog.list_items(
            session,
            business_id=business_id,
            statuses=["active"],
            item_type=None,
            category_id=category_id,
            q=None,
            before_id=None,
            limit=20,
        )
        for item in items:
            found.setdefault(item.id, item)
    kinds = {"service": "labour", "part": "part", "product": "other"}
    out = [
        {
            "catalog_item_id": item.id,
            "kind": kinds[item.type],
            "description": item.title,
            "unit_amount": item.price_min,
            "price_max": item.price_max,
            "freshness": catalog.freshness(item.last_confirmed_at, now),
        }
        for item in found.values()
        if item.type in kinds
    ]
    order = {"labour": 0, "part": 1, "other": 2}
    return sorted(out, key=lambda s: (order[s["kind"]], s["description"]))[:12]


# --- customer: compare, approve, decline --------------------------------------------------------


async def _customer_quote(
    session: AsyncSession, *, customer_ref: str, quote_id: UUID, lock: bool = False
) -> Quote:
    quote = await repo.get(session, quote_id, lock=lock)
    if quote is None or quote.customer_ref != customer_ref or quote.status == "draft":
        raise NotFound("quote.not_found")
    return quote


async def customer_view(
    session: AsyncSession, *, customer_ref: str, request_id: UUID, now: datetime
) -> dict[str, Any]:
    """Everything the compare screen needs except shop cards (the API adds those)."""
    quotes = [
        q
        for q in await repo.for_request(session, request_id)
        if q.customer_ref == customer_ref and q.status not in HIDDEN_FROM_CUSTOMER
    ]
    by_quote = await repo.lines(session, [q.id for q in quotes])
    distances = await requests.distances_for(session, request_id)
    shops = {q.business_id for q in quotes}
    counts = await repo.approved_snapshots_count(session, list(shops), now - pure.REPEAT_WINDOW)
    return {
        "quotes": quotes,
        "lines": by_quote,
        "distances": distances,
        "approved_counts": counts,
        "snapshots": {
            q.id: s
            for q in quotes
            if q.status == "approved" and (s := await repo.snapshot_for_quote(session, q.id))
        },
    }


def offers(
    quotes: list[Quote],
    lines: dict[UUID, list[QuoteLine]],
    distances: dict[UUID, int | None],
    tiers: dict[UUID, str],
) -> list[pure.Offer]:
    return [
        pure.Offer(
            quote_id=q.id,
            total_amount=q.total_amount,
            turnaround_hours=q.turnaround_hours,
            warranty_days=q.warranty_days,
            part_grades=tuple(line.part_grade for line in lines[q.id] if line.part_grade),
            distance_m=distances.get(q.business_id),
            verification_tier=tiers.get(q.business_id, "none"),
        )
        for q in quotes
        if q.status in ("sent", "approved")
    ]


def _unavailable(quote: Quote) -> AppError:
    codes = {
        "expired": "quote.expired",
        "withdrawn": "quote.withdrawn",
        "superseded": "quote.superseded",
        "declined": "quote.declined",
        "not_chosen": "quote.not_chosen",
        "approved": "quote.already_approved",
    }
    return AppError(
        codes.get(quote.status, "quote.not_open"), status=409, title="This quote is not open"
    )


async def _guard_decision(
    session: AsyncSession, quote: Quote, if_match: str | None, now: datetime
) -> None:
    if quote.status != "sent":
        raise _unavailable(quote)
    # "*" would mean "whatever it says now"; a customer decides on the content they were shown.
    require_match(if_match, etag_of(quote), allow_wildcard=False)
    if quote.valid_until is not None and quote.valid_until <= now:
        async with system_context(session):
            quote.status = "expired"
            quote.decided_at = now
            await session.flush()
        await enqueue(session, EXPIRED, {"quote_id": str(quote.id)})
        raise AppError("quote.expired", status=409, title="This quote has expired", persist=True)


async def approve(
    session: AsyncSession,
    *,
    customer_ref: str,
    quote_id: UUID,
    if_match: str | None,
    now: datetime,
) -> tuple[Quote, QuoteSnapshot]:
    seen = await _customer_quote(session, customer_ref=customer_ref, quote_id=quote_id)
    await lock_request(session, seen.request_id)  # one decision per request at a time
    quote = await _customer_quote(session, customer_ref=customer_ref, quote_id=quote_id, lock=True)
    if quote.status == "approved":  # retry after a lost answer: same quote, same answer
        require_match(if_match, etag_of(quote), allow_wildcard=False)
        snapshot = await repo.snapshot_for_quote(session, quote.id)
        assert snapshot is not None
        return quote, snapshot
    await _guard_decision(session, quote, if_match, now)
    facts = await requests.facts(session, quote.request_id)
    if facts is None:
        raise NotFound("request.not_found")
    _open_request(facts, now)
    lines = (await repo.lines(session, [quote.id]))[quote.id]
    shop = await businesses.get_business(session, quote.business_id)
    async with system_context(session):
        repeat = await tickets.completed_with_shop(
            session,
            customer_ref=customer_ref,
            business_id=quote.business_id,
            since=now - pure.REPEAT_WINDOW,
        )
        attribution = pure.attribute(
            walk_in=quote.walk_in,
            repeat_customer=repeat,
            request_created_at=facts.created_at,
            approved_at=now,
        )
        body = pure.jsonable(
            {
                "schema": 1,
                "quote": {
                    **_content(quote, lines),
                    "content_hash": quote.content_hash.hex() if quote.content_hash else None,
                    "sent_at": quote.sent_at,
                    "valid_until": quote.valid_until,
                },
                "shop": {
                    "id": shop.id,
                    "name": shop.name,
                    "slug": shop.slug,
                    "verification_tier": shop.verification_tier,
                },
                "request": {
                    "id": facts.id,
                    "public_code": facts.public_code,
                    "category_id": facts.category_id,
                    "fault_code": facts.fault_code,
                    "district_id": facts.district_id,
                },
                "attribution": {"flag": attribution.flag, "basis": attribution.basis},
                "approved": {"at": now, "by": customer_ref},
            }
        )
        snapshot = QuoteSnapshot(
            id=uuid7(),
            quote_id=quote.id,
            request_id=quote.request_id,
            business_id=quote.business_id,
            attribution=attribution.flag,
            attribution_basis=attribution.basis,
            approved_by_ref=customer_ref,
            approved_at=now,
            body=body,
            sha256=pure.sha256(body),
        )
        session.add(snapshot)
        quote.status = "approved"
        quote.decided_at = now
        quote.updated_at = now
        await session.flush()
        others = await repo.close_others(
            session, request_id=quote.request_id, keep=quote.id, now=now
        )
        await requests.mark_approved(
            session, request_id=quote.request_id, business_id=quote.business_id, now=now
        )
    await tickets.open_for_approval(
        session,
        tickets.OpenData(
            quote_id=quote.id,
            snapshot_id=snapshot.id,
            request_id=quote.request_id,
            business_id=quote.business_id,
            customer_ref=customer_ref,
            category_id=facts.category_id,
            currency=quote.currency,
            total_amount=quote.total_amount,
            warranty_days=quote.warranty_days,
            turnaround_hours=quote.turnaround_hours,
            lang=quote.lang,
            walk_in=quote.walk_in,
            approved_at=now,
        ),
    )
    await enqueue(session, APPROVED, {"quote_id": str(quote.id)})
    for other in others:
        await enqueue(session, NOT_CHOSEN, {"quote_id": str(other.id)})
    return quote, snapshot


async def decline(
    session: AsyncSession,
    *,
    customer_ref: str,
    quote_id: UUID,
    if_match: str | None,
    now: datetime,
) -> Quote:
    quote = await _customer_quote(session, customer_ref=customer_ref, quote_id=quote_id, lock=True)
    if quote.status == "declined":
        return quote
    await _guard_decision(session, quote, if_match, now)
    async with system_context(session):
        quote.status = "declined"
        quote.decided_at = now
        quote.updated_at = now
        await session.flush()
    await enqueue(session, DECLINED, {"quote_id": str(quote.id)})
    return quote


async def counts_for_requests(
    session: AsyncSession, request_ids: list[UUID]
) -> dict[UUID, tuple[int, UUID | None]]:
    return await repo.counts_for_requests(session, request_ids)


async def snapshot_of(session: AsyncSession, quote_id: UUID) -> QuoteSnapshot | None:
    return await repo.snapshot_for_quote(session, quote_id)


# --- merge, workers, metrics --------------------------------------------------------------------


async def claim_guest_quotes(
    session: AsyncSession, ctx: QuotesContext, *, user_id: UUID, phone: str
) -> int:
    """After sign-in: quotes addressed to the guest identity of this phone become the account's."""
    async with system_context(session):
        return await repo.claim(
            session,
            guest_ref=requests.guest_ref(ctx.requests, phone),
            user_ref=requests.user_ref(user_id),
        )


async def load_for_worker(session: AsyncSession, quote_id: UUID) -> Quote | None:
    async with system_context(session):
        return await repo.get(session, quote_id)


async def lines_for_worker(session: AsyncSession, quote_id: UUID) -> list[QuoteLine]:
    async with system_context(session):
        return (await repo.lines(session, [quote_id]))[quote_id]


async def withdraw_for_request(session: AsyncSession, request_id: UUID, *, now: datetime) -> int:
    async with system_context(session):
        return len(await repo.withdraw_open_for_request(session, request_id, now))


async def sweep(session: AsyncSession, *, now: datetime) -> int:
    """Quotes past their validity become `expired` and their shops are told in the app."""
    async with system_context(session):
        due = await repo.expire_due(session, now)
    for quote in due:
        await enqueue(session, EXPIRED, {"quote_id": str(quote.id)})
    return len(due)


async def metrics(session: AsyncSession, *, since: datetime) -> dict[str, Any]:
    with_quote, median, p90, total = await repo.first_quote_seconds(session, since)
    per_request = await repo.quotes_per_request(session, since)
    by_status = await repo.status_counts(session, since)
    decided = by_status.get("approved", 0) + by_status.get("declined", 0)
    return {
        "requests_with_quote": with_quote,
        "quotes_sent": total,
        "median_first_quote_seconds": median,
        "p90_first_quote_seconds": p90,
        "requests_with_three_or_more": sum(1 for n in per_request if n >= 3),
        "by_status": by_status,
        "acceptance_rate": (by_status.get("approved", 0) / decided) if decided else None,
    }


__all__ = [
    "APPROVED",
    "DECLINED",
    "EXPIRED",
    "HIDDEN_FROM_CUSTOMER",
    "NOT_CHOSEN",
    "SENT",
    "DraftData",
    "LineData",
    "QuotesContext",
    "approve",
    "claim_guest_quotes",
    "counts_for_requests",
    "create_draft",
    "customer_view",
    "decline",
    "etag_of",
    "lines_for_worker",
    "load_for_worker",
    "metrics",
    "offers",
    "revise",
    "send",
    "shop_quote",
    "shop_quotes",
    "snapshot_of",
    "suggestions",
    "sweep",
    "update_draft",
    "withdraw",
    "withdraw_for_request",
]


async def shop_counts(
    session: AsyncSession, business_id: UUID, *, since: datetime
) -> dict[str, int]:
    """Quotes this shop sent since `since`, by outcome (caller set the business context)."""
    return await repo.shop_status_counts(session, business_id, since)


async def shop_waiting(session: AsyncSession, business_id: UUID) -> int:
    """Sent quotes still waiting for the customer to decide."""
    return await repo.shop_sent_count(session, business_id)


# --- attribution audit (S18) -------------------------------------------------------------------


async def snapshot(session: AsyncSession, snapshot_id: UUID) -> QuoteSnapshot | None:
    """Call inside the system context."""
    return await session.get(QuoteSnapshot, snapshot_id)


async def audit_rows(
    session: AsyncSession, *, since: datetime, limit: int
) -> list[tuple[QuoteSnapshot, bool, str]]:
    """(snapshot, walk-in, the quote's current customer reference), newest first. System context."""
    return await repo.audit_rows(session, since=since, limit=limit)


async def legacy_repeat(
    session: AsyncSession,
    *,
    customer_ref: str,
    business_id: UUID,
    since: datetime,
    before: datetime,
) -> bool:
    """The rule used before S18: an earlier approval, completed or not."""
    return await repo.prior_approval_with_shop(
        session, customer_ref=customer_ref, business_id=business_id, since=since, before=before
    )
