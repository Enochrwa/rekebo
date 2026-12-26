"""Deposits on hold, dispute settlement and reconciliation (S17, ADR-0036).

Customers must be signed in to move money (a tracking link only reads). Shops see their own;
staff with `billing.manage` act on money nobody else may move."""

from datetime import date, datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessPrincipal,
    CurrentPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.api.v1.billing import IdemKey
from app.api.v1.payments import AdminPaymentOut, _admin_out, _provider
from app.api.v1.quotes import _who
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound, TooManyRequests
from app.core.idempotency import begin_idempotent
from app.core.payments import (
    CollectionRequest,
    CollectionResult,
    PaymentProvider,
    ProviderUnavailable,
)
from app.core.phone import normalise_phone
from app.db.locks import lock_request
from app.db.rls import system_context
from app.db.session import DbSession, get_sessionmaker
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.disputes import service as disputes
from app.modules.identity import service as identity
from app.modules.payments import service as payments
from app.modules.payments.service import commission as commission_rows
from app.modules.payments.service import hold_rules as rules
from app.modules.payments.service import holds
from app.modules.payments.service.holds import ReconciliationItem, ReconciliationRun
from app.modules.tickets import service as tickets
from app.workers import billing as flows
from app.workers import commission as commissions
from app.workers import holds as deposits
from app.workers import payments as collection
from app.workers import reconciliation

router = APIRouter(tags=["deposits"])

Members = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("billing.manage"))]

Milestone = Literal["parts", "completion"]


class DepositOut(BaseModel):
    id: UUID
    ticket_id: UUID
    reference: str
    milestone: Milestone
    amount: int
    currency: str
    note: str | None
    state: Literal[
        "requested",
        "paying",
        "held",
        "disputed",
        "releasing",
        "released",
        "refunding",
        "refunded",
        "split",
        "stuck",
        "cancelled",
    ]
    held: int  # still on hold at the provider
    released_amount: int
    refunded_amount: int
    release_due_at: datetime | None
    failure_code: str | None  # why the last prompt failed
    phone_last4: str | None
    created_at: datetime
    can_pay: bool
    can_release: bool
    can_cancel: bool
    can_refund: bool
    # S18, shown to the shop and staff only: the frozen rate and what has been taken so far.
    commission_bps: int | None
    commission_charged: int | None


class TicketDepositsOut(BaseModel):
    enabled: bool  # new requests and payments are possible
    items: list[DepositOut]
    max_parts: int  # the most a new parts deposit may ask; 0 when none may be opened
    max_completion: int
    # S18, for the shop only: the rate a new request would carry, and whether to accept terms first.
    commission_bps: int | None = None
    commission_terms_required: bool = False


class ShopDepositsOut(BaseModel):
    held_total: int
    released_total: int
    refunded_total: int
    commission_total: int
    items: list[DepositOut]


class DepositRequestIn(BaseModel):
    amount: int = Field(ge=rules.MIN_DEPOSIT, le=100_000_000)
    milestone: Milestone
    note: str | None = Field(default=None, max_length=140)


class DepositPayIn(BaseModel):
    phone: str | None = Field(default=None, max_length=32)


class DepositRefundIn(BaseModel):
    amount: int | None = Field(default=None, ge=1)  # default: everything still held


def _enabled(request: Request) -> bool:
    return bool(request.app.state.settings.psp_holds_enabled) and (
        request.app.state.payments is not None
    )


def _require_enabled(request: Request) -> None:
    if not _enabled(request):
        raise AppError("deposit.unavailable", status=409, title="Deposits are not available")


async def _out(
    session: AsyncSession, deposit: holds.Deposit, *, side: str, enabled: bool
) -> DepositOut:
    """Call inside the system context."""
    transfers = await holds.transfers_of(session, deposit.id)
    running = next((t for t in transfers if t.status in payments.OPEN), None)
    collects = [t for t in transfers if t.kind == "collect"]
    last = collects[-1] if collects else None
    blocked = await deposits.blocking_dispute(session, deposit) is not None
    free = await deposits.unallocated(session, deposit)
    held = deposit.funded_amount - deposit.released_amount - deposit.refunded_amount
    customer = side == "customer"
    return DepositOut(
        id=deposit.id,
        ticket_id=deposit.ticket_id,
        reference=deposit.reference,
        milestone=deposit.milestone,
        amount=deposit.amount,
        currency=deposit.currency,
        note=deposit.note,
        state=rules.state_of(
            status=deposit.status,
            funded=deposit.funded_amount,
            released=deposit.released_amount,
            refunded=deposit.refunded_amount,
            open_kind=running.kind if running else None,
            blocked=blocked,
            stuck=deposit.stuck,
        ),
        held=held,
        released_amount=deposit.released_amount,
        refunded_amount=deposit.refunded_amount,
        release_due_at=deposit.release_due_at if deposit.status == "held" else None,
        failure_code=last.failure_code if last and deposit.status == "requested" else None,
        phone_last4=(last.phone_last4 or None) if last and customer else None,
        created_at=deposit.created_at,
        can_pay=customer and enabled and deposit.status == "requested" and running is None,
        can_release=customer and deposit.status == "held" and free > 0 and not blocked,
        can_cancel=side == "shop" and deposit.status == "requested" and running is None,
        can_refund=side == "shop" and deposit.status == "held" and free > 0,
        commission_bps=None if customer else deposit.commission_bps,
        commission_charged=None
        if customer
        else sum(t.commission for t in transfers if t.status == "succeeded"),
    )


async def _ticket_view(
    session: AsyncSession, request: Request, ticket: Any, *, side: str
) -> TicketDepositsOut:
    enabled = _enabled(request)
    async with system_context(session):
        rows = await holds.for_ticket(session, ticket.id)
        limits = {"parts": 0, "completion": 0}
        if enabled and ticket.status in rules.REQUESTABLE:
            committed = sum(d.amount for d in rows if d.status in holds.LIVE) + sum(
                d.released_amount for d in rows if d.status == "closed"
            )
            for milestone in limits:
                if any(d.milestone == milestone and d.status in holds.LIVE for d in rows):
                    continue
                limit = rules.limit_for(
                    milestone,
                    total=ticket.total_amount,
                    committed=committed,
                    parts_percent=request.app.state.settings.hold_parts_max_percent,
                )
                limits[milestone] = limit if limit >= rules.MIN_DEPOSIT else 0
        items = [await _out(session, d, side=side, enabled=enabled) for d in rows]
        terms = None
        if side == "shop":
            terms = await commissions.terms_for(
                session,
                business_id=ticket.business_id,
                ticket_id=ticket.id,
                settings=request.app.state.settings,
            )
    return TicketDepositsOut(
        commission_bps=terms.bps if terms else None,
        commission_terms_required=bool(terms and terms.bps and not terms.accepted),
        enabled=enabled,
        items=items,
        max_parts=limits["parts"],
        max_completion=limits["completion"],
    )


# --- the shop ---------------------------------------


@router.get(
    "/businesses/{business_id}/tickets/{ticket_id}/deposits", response_model=TicketDepositsOut
)
async def shop_ticket_deposits(
    business_id: UUID, ticket_id: UUID, me: Members, session: DbSession, request: Request
) -> TicketDepositsOut:
    ticket = await tickets.shop_ticket(session, business_id, ticket_id)
    return await _ticket_view(session, request, ticket, side="shop")


@router.post(
    "/businesses/{business_id}/tickets/{ticket_id}/deposits",
    response_model=TicketDepositsOut,
    status_code=201,
)
async def request_deposit(
    business_id: UUID,
    ticket_id: UUID,
    body: DepositRequestIn,
    me: Members,
    session: DbSession,
    request: Request,
    key: IdemKey,
) -> Any:
    """Ask the customer to put money on hold for a milestone."""
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"user:{me.user_id}",
        fingerprint=f"deposit:{ticket_id}:{body.milestone}:{body.amount}",
    )
    if handle.replay:
        return handle.replay.body
    _require_enabled(request)
    await tickets.shop_ticket(session, business_id, ticket_id)
    await lock_request(session, ticket_id)  # one request at a time per repair
    ticket = await tickets.shop_ticket(session, business_id, ticket_id)
    view = await _ticket_view(session, request, ticket, side="shop")
    limit = view.max_parts if body.milestone == "parts" else view.max_completion
    if body.amount > limit:
        raise AppError(
            "deposit.over_limit",
            status=422,
            title="That is more than may be held for this repair",
            extra={"max": limit},
        )
    owners = await businesses.member_ids(session, business_id, roles=("owner",))
    now = utcnow()
    async with system_context(session):
        terms = await commissions.terms_for(
            session,
            business_id=business_id,
            ticket_id=ticket.id,
            settings=request.app.state.settings,
        )
        if terms.bps and not terms.accepted:
            raise AppError(
                "commission.terms_required",
                status=409,
                title="The owner must accept the commission terms first",
            )
        deposit = holds.Deposit(
            commission_bps=terms.bps,
            commission_basis=terms.basis,
            business_id=business_id,
            ticket_id=ticket.id,
            reference=holds.new_reference("DEP"),
            customer_ref=ticket.customer_ref,
            milestone=body.milestone,
            amount=body.amount,
            currency=ticket.currency,
            note=(body.note or "").strip() or None,
            status="requested",
            requested_by=me.user_id,
            # Releases are only ever paid to an owner's verified sign-in number.
            payee_user_id=me.user_id if me.user_id in owners else owners[0],
            expires_at=now + rules.REQUEST_TTL,
            created_at=now,
            updated_at=now,
        )
        session.add(deposit)
        await session.flush()
        await audit.record(
            session,
            action="deposit.requested",
            entity_type="deposit",
            entity_id=deposit.id,
            actor_user_id=me.user_id,
            meta={"amount": deposit.amount, "milestone": deposit.milestone},
        )
        await deposits.tell(session, deposit, customer="requested", dedupe=str(deposit.id))
    out = await _ticket_view(session, request, ticket, side="shop")
    await handle.complete(201, out.model_dump(mode="json"))
    return out


async def _shop_deposit(
    session: AsyncSession, business_id: UUID, deposit_id: UUID
) -> holds.Deposit:
    deposit = await holds.get(session, deposit_id, lock=True)
    if deposit.business_id != business_id:
        raise NotFound("deposit.not_found")
    return deposit


@router.post("/businesses/{business_id}/deposits/{deposit_id}/cancel", response_model=DepositOut)
async def cancel_deposit(
    business_id: UUID, deposit_id: UUID, me: Members, session: DbSession, request: Request
) -> DepositOut:
    async with system_context(session):
        deposit = await _shop_deposit(session, business_id, deposit_id)
        running = any(
            t.status in payments.OPEN for t in await holds.transfers_of(session, deposit.id)
        )
        if deposit.status != "requested" or running:
            raise AppError("deposit.state", status=409, title="This deposit cannot be cancelled")
        deposit.status, deposit.updated_at = "cancelled", utcnow()
        await audit.record(
            session,
            action="deposit.cancelled",
            entity_type="deposit",
            entity_id=deposit.id,
            actor_user_id=me.user_id,
        )
        await session.flush()
        return await _out(session, deposit, side="shop", enabled=_enabled(request))


@router.post("/businesses/{business_id}/deposits/{deposit_id}/refund", response_model=DepositOut)
async def shop_refund(
    business_id: UUID,
    deposit_id: UUID,
    body: DepositRefundIn,
    me: Members,
    session: DbSession,
    request: Request,
    provider: Annotated[PaymentProvider, Depends(_provider)],
    key: IdemKey,
) -> Any:
    """Give held money back. Always allowed: it only moves towards the customer."""
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"user:{me.user_id}",
        fingerprint=f"refund:{deposit_id}:{body.amount}",
    )
    if handle.replay:
        return handle.replay.body
    async with system_context(session):
        deposit = await _shop_deposit(session, business_id, deposit_id)
        free = await deposits.unallocated(session, deposit)
        await deposits.queue_out(
            session,
            deposit,
            kind="refund",
            amount=free if body.amount is None else body.amount,
            reason="shop",
            provider=provider.name,
            now=utcnow(),
            actor_id=me.user_id,
        )
        out = await _out(session, deposit, side="shop", enabled=_enabled(request))
    await handle.complete(200, out.model_dump(mode="json"))
    return out


@router.get("/businesses/{business_id}/deposits", response_model=ShopDepositsOut)
async def shop_deposits(
    business_id: UUID,
    me: Members,
    session: DbSession,
    request: Request,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ShopDepositsOut:
    async with system_context(session):
        held, released, refunded = await holds.totals(session, business_id)
        rows = await holds.for_business(session, business_id, limit=limit)
        items = [await _out(session, d, side="shop", enabled=_enabled(request)) for d in rows]
        charged = sum(
            m.commission
            for m in await commission_rows.movements(
                session, business_id=business_id, charged_only=True
            )
        )
    return ShopDepositsOut(
        held_total=held,
        released_total=released,
        refunded_total=refunded,
        commission_total=charged,
        items=items,
    )


# --- the customer ---------------------------------------


async def _mine(
    session: AsyncSession, request: Request, me: Any, deposit_id: UUID
) -> tuple[holds.Deposit, str]:
    """The deposit, if it is on one of the caller's own repairs."""
    ref = await _who(session, request.app.state.quotes, me, None)
    async with system_context(session):
        deposit = await holds.get(session, deposit_id)
    try:
        await tickets.customer_ticket(session, ref, deposit.ticket_id)
    except NotFound as exc:
        raise NotFound("deposit.not_found") from exc
    return deposit, ref


@router.get("/me/tickets/{ticket_id}/deposits", response_model=TicketDepositsOut)
async def my_ticket_deposits(
    ticket_id: UUID, me: CurrentPrincipal, session: DbSession, request: Request
) -> TicketDepositsOut:
    ref = await _who(session, request.app.state.quotes, me, None)
    ticket = await tickets.customer_ticket(session, ref, ticket_id)
    out = await _ticket_view(session, request, ticket, side="customer")
    out.max_parts = out.max_completion = 0  # only a shop asks
    return out


@router.post("/me/deposits/{deposit_id}/pay", response_model=DepositOut, status_code=201)
async def pay_deposit(
    deposit_id: UUID,
    body: DepositPayIn,
    me: CurrentPrincipal,
    session: DbSession,
    request: Request,
    provider: Annotated[PaymentProvider, Depends(_provider)],
    key: IdemKey,
) -> Any:
    """Send the approval prompt. The provider holds what the customer approves."""
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"user:{me.user_id}",
        fingerprint=f"hold:{deposit_id}:{body.phone or ''}",
    )
    if handle.replay:
        return handle.replay.body
    _require_enabled(request)
    found, ref = await _mine(session, request, me, deposit_id)
    raw = body.phone or await identity.phone_of(session, me.user_id)
    phone = normalise_phone(raw) if raw else None
    if phone is None or not phone.startswith("+250"):
        raise AppError("payment.phone_invalid", status=422, title="Enter a Rwandan mobile number")
    settings = request.app.state.settings
    now = utcnow()
    async with system_context(session):
        deposit = await holds.get(session, found.id, lock=True)
        transfers = await holds.transfers_of(session, deposit.id)
        if deposit.status != "requested" or now >= deposit.expires_at:
            raise AppError(
                "deposit.state", status=409, title="This deposit is not waiting for money"
            )
        if any(t.status in payments.OPEN for t in transfers):
            raise AppError("payment.in_progress", status=409, title="A payment is being confirmed")
        recent = [t for t in transfers if t.created_at > now - timedelta(hours=1)]
        if len(recent) >= settings.psp_hourly_limit:
            raise TooManyRequests("payment.limit_reached", retry_after=3600)
        deposit.customer_ref = ref  # a guest who signed in now gets the notices
        row = await holds.add(
            session,
            business_id=deposit.business_id,
            deposit_id=deposit.id,
            kind="collect",
            reason="customer",
            provider=provider.name,
            amount=deposit.amount,
            currency=deposit.currency,
            now=now,
            ttl=timedelta(seconds=settings.psp_intent_ttl_seconds),
            initiated_by=me.user_id,
            phone_last4=phone[-4:],
        )
        transfer_id = row.id
        ask = CollectionRequest(
            reference=row.reference,
            amount=row.amount,
            currency=row.currency,
            phone=phone,
            description=f"Rekebo {deposit.reference}",
            hold=True,
        )
    await session.commit()  # on record before the provider hears of it; no lock held meanwhile
    try:
        result: CollectionResult | None = await provider.collect(ask)
    except ProviderUnavailable:
        result = None
    async with system_context(session):
        if result is not None:
            await deposits.record_sent(session, transfer_id, result, now=utcnow())
        out = await _out(
            session, await holds.get(session, deposit_id), side="customer", enabled=True
        )
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.post("/me/deposits/{deposit_id}/check", response_model=DepositOut)
async def check_deposit(
    deposit_id: UUID, me: CurrentPrincipal, session: DbSession, request: Request
) -> DepositOut:
    """Screens poll this while the prompt is on the customer's phone."""
    await _mine(session, request, me, deposit_id)
    now = utcnow()
    async with system_context(session):
        due = [
            t.id
            for t in await holds.transfers_of(session, deposit_id)
            if t.status in payments.OPEN and (now - t.updated_at).total_seconds() >= 3
        ]
    provider: PaymentProvider | None = request.app.state.payments
    if due and provider is not None:
        await session.commit()
        for transfer_id in due:
            await deposits.check(get_sessionmaker(), provider, transfer_id)
    async with system_context(session):
        deposit = await holds.get(session, deposit_id)
        return await _out(session, deposit, side="customer", enabled=_enabled(request))


@router.post("/me/deposits/{deposit_id}/release", response_model=DepositOut)
async def release_deposit(
    deposit_id: UUID,
    me: CurrentPrincipal,
    session: DbSession,
    request: Request,
    provider: Annotated[PaymentProvider, Depends(_provider)],
    key: IdemKey,
) -> Any:
    """The customer is satisfied early and lets the shop have the money."""
    handle = await begin_idempotent(
        session, key=key, principal=f"user:{me.user_id}", fingerprint=f"release:{deposit_id}"
    )
    if handle.replay:
        return handle.replay.body
    await _mine(session, request, me, deposit_id)
    async with system_context(session):
        deposit = await holds.get(session, deposit_id, lock=True)
        if await deposits.blocking_dispute(session, deposit) is not None:
            raise AppError("deposit.disputed", status=409, title="A case is open on this repair")
        await deposits.queue_out(
            session,
            deposit,
            kind="release",
            amount=await deposits.unallocated(session, deposit),
            reason="customer",
            provider=provider.name,
            now=utcnow(),
            actor_id=me.user_id,
        )
        out = await _out(session, deposit, side="customer", enabled=_enabled(request))
    await handle.complete(200, out.model_dump(mode="json"))
    return out


# --- staff: disputes ---------------------------------------


class SettlementOut(BaseModel):
    dispute_id: UUID
    status: str
    outcome: str | None
    wanted: str
    held: int  # waiting for a decision
    currency: str
    can_settle: bool
    items: list[DepositOut]


class SettlementIn(BaseModel):
    refund_amount: int = Field(ge=0)


async def _settlement(session: AsyncSession, dispute_id: UUID) -> tuple[SettlementOut, list[UUID]]:
    """Call inside the system context. Also returns the deposits still awaiting a share-out."""
    dispute = await disputes.load(session, dispute_id)
    rows = await holds.for_ticket(session, dispute.ticket_id)
    waiting: list[UUID] = []
    held = 0
    for d in rows:
        if d.status == "held" and d.settled_dispute_id != dispute.id:
            free = await deposits.unallocated(session, d)
            if free > 0:
                waiting.append(d.id)
                held += free
    out = SettlementOut(
        dispute_id=dispute.id,
        status=dispute.status,
        outcome=dispute.outcome,
        wanted=dispute.wanted,
        held=held,
        currency=rows[0].currency if rows else "RWF",
        can_settle=dispute.status == "resolved" and held > 0,
        items=[await _out(session, d, side="staff", enabled=False) for d in rows],
    )
    return out, waiting


@router.get("/admin/disputes/{dispute_id}/settlement", response_model=SettlementOut)
async def settlement(dispute_id: UUID, me: Staff, session: DbSession) -> SettlementOut:
    async with system_context(session):
        return (await _settlement(session, dispute_id))[0]


@router.post("/admin/disputes/{dispute_id}/settlement", response_model=SettlementOut)
async def settle(
    dispute_id: UUID,
    body: SettlementIn,
    me: Staff,
    session: DbSession,
    provider: Annotated[PaymentProvider, Depends(_provider)],
) -> SettlementOut:
    """Share the held money of a decided case between the customer and the shop."""
    async with system_context(session):
        dispute = await disputes.load(session, dispute_id)
        await flows.shop_context(session, dispute.business_id)
        if await businesses.get_membership(
            session, user_id=me.user_id, business_id=dispute.business_id
        ):
            raise AppError("billing.own_shop", status=403, title="Someone else must decide this")
        view, waiting = await _settlement(session, dispute_id)
        if not view.can_settle:
            raise AppError("deposit.nothing_to_settle", status=409, title="Nothing to settle")
        locked = [await holds.get(session, i, lock=True) for i in sorted(waiting)]
        free = [await deposits.unallocated(session, d) for d in locked]
        if body.refund_amount > sum(free):
            raise AppError(
                "deposit.over_limit",
                status=422,
                title="That is more than is being held",
                extra={"max": sum(free)},
            )
        now = utcnow()
        for deposit, (back, on) in zip(locked, rules.split(body.refund_amount, free), strict=True):
            deposit.settled_dispute_id = dispute.id
            for kind, amount in (("refund", back), ("release", on)):
                if amount:
                    await deposits.queue_out(
                        session,
                        deposit,
                        kind=kind,
                        amount=amount,
                        reason="dispute",
                        provider=provider.name,
                        now=now,
                        actor_id=me.user_id,
                    )
        await audit.record(
            session,
            action="dispute.money_settled",
            entity_type="dispute",
            entity_id=dispute.id,
            actor_user_id=me.user_id,
            actor_type="admin",
            meta={"refund": body.refund_amount, "release": sum(free) - body.refund_amount},
        )
        await session.flush()
        return (await _settlement(session, dispute_id))[0]


# --- staff: money that needs a person ---------------------------------------


class MoneyExceptionOut(BaseModel):
    kind: Literal["failed_transfer", "awaiting_settlement"]
    business_name: str
    amount: int
    currency: str
    deposit_reference: str
    transfer_id: UUID | None = None
    transfer_kind: str | None = None
    failure_code: str | None = None
    dispute_id: UUID | None = None


@router.get("/admin/billing/deposits/exceptions", response_model=list[MoneyExceptionOut])
async def exceptions(me: Staff, session: DbSession) -> list[MoneyExceptionOut]:
    """Failed releases and refunds, then decided cases whose money is still on hold."""
    out: list[MoneyExceptionOut] = []
    async with system_context(session):
        for t in await holds.failed(session):
            assert t.deposit_id
            d = await holds.get(session, t.deposit_id)
            shop = await businesses.get_business(session, d.business_id)
            out.append(
                MoneyExceptionOut(
                    kind="failed_transfer",
                    business_name=shop.name,
                    amount=t.amount,
                    currency=t.currency,
                    deposit_reference=d.reference,
                    transfer_id=t.id,
                    transfer_kind=t.kind,
                    failure_code=t.failure_code,
                )
            )
        for deposit_id in await holds.held_ids(session, limit=500):
            d = await holds.get(session, deposit_id)
            if d.status != "held":
                continue
            blocking = await deposits.blocking_dispute(session, d)
            if blocking is None or (await disputes.load(session, blocking)).status != "resolved":
                continue
            free = await deposits.unallocated(session, d)
            if free > 0:
                shop = await businesses.get_business(session, d.business_id)
                out.append(
                    MoneyExceptionOut(
                        kind="awaiting_settlement",
                        business_name=shop.name,
                        amount=free,
                        currency=d.currency,
                        deposit_reference=d.reference,
                        dispute_id=blocking,
                    )
                )
    return out


@router.post("/admin/billing/transfers/{transfer_id}/retry", status_code=204)
async def retry_transfer(
    transfer_id: UUID,
    me: Staff,
    session: DbSession,
    provider: Annotated[PaymentProvider, Depends(_provider)],
) -> None:
    async with system_context(session):
        old = await holds.transfer(session, transfer_id)
        if old.kind == "collect" or old.status != "failed" or old.deposit_id is None:
            raise AppError("deposit.state", status=409, title="This cannot be retried")
        deposit = await holds.get(session, old.deposit_id, lock=True)
        if not deposit.stuck:
            raise AppError("deposit.state", status=409, title="Already dealt with")
        await deposits.queue_out(
            session,
            deposit,
            kind=old.kind,
            amount=old.amount,
            reason="dispute" if old.reason == "dispute" else "staff",
            provider=provider.name,
            now=utcnow(),
            actor_id=me.user_id,
        )


@router.post("/admin/billing/payments/{payment_id}/refund", response_model=AdminPaymentOut)
async def refund_payment(
    payment_id: UUID,
    me: Staff,
    session: DbSession,
    provider: Annotated[PaymentProvider, Depends(_provider)],
) -> AdminPaymentOut:
    """Send an unapplied invoice payment back through the provider."""
    async with system_context(session):
        intent = await payments.get(session, payment_id)
        await flows.shop_context(session, intent.business_id)
        if await businesses.get_membership(
            session, user_id=me.user_id, business_id=intent.business_id
        ):
            raise AppError("billing.own_shop", status=403, title="Someone else must decide this")
        await collection.order_refund(session, payment_id, actor_id=me.user_id, now=utcnow())
        await audit.record(
            session,
            action="billing.refund_ordered",
            entity_type="payment",
            entity_id=payment_id,
            actor_user_id=me.user_id,
        )
        return await _admin_out(session, payment_id)


# --- staff: reconciliation ---------------------------------------


class ReconcileIn(BaseModel):
    period_from: date
    period_to: date
    csv: str = Field(min_length=1, max_length=600_000)


class ReconciliationItemOut(BaseModel):
    id: UUID
    reference: str
    issue: str
    ours: int | None
    theirs: int | None
    note: str | None
    resolved_at: datetime | None


class ReconciliationRunOut(BaseModel):
    id: UUID
    period_from: date
    period_to: date
    matched: int
    issues: int
    open_issues: int
    created_at: datetime
    items: list[ReconciliationItemOut]


class BookCheckOut(BaseModel):
    check: str
    expected: int
    actual: int
    ok: bool


class ReconciliationNoteIn(BaseModel):
    note: str = Field(min_length=3, max_length=200)


async def _run_out(
    session: AsyncSession, run: ReconciliationRun, *, items: bool
) -> ReconciliationRunOut:
    rows = (
        (
            await session.execute(
                select(ReconciliationItem)
                .where(ReconciliationItem.run_id == run.id)
                .order_by(ReconciliationItem.issue, ReconciliationItem.reference)
            )
        )
        .scalars()
        .all()
    )
    return ReconciliationRunOut(
        id=run.id,
        period_from=run.period_from,
        period_to=run.period_to,
        matched=run.matched,
        issues=run.issues,
        open_issues=sum(1 for r in rows if r.resolved_at is None),
        created_at=run.created_at,
        items=[ReconciliationItemOut.model_validate(r, from_attributes=True) for r in rows]
        if items
        else [],
    )


@router.post("/admin/billing/reconciliations", response_model=ReconciliationRunOut, status_code=201)
async def reconcile(
    body: ReconcileIn,
    me: Staff,
    session: DbSession,
    provider: Annotated[PaymentProvider, Depends(_provider)],
) -> ReconciliationRunOut:
    async with system_context(session):
        run = await reconciliation.run(
            session,
            provider=provider.name,
            period_from=body.period_from,
            period_to=body.period_to,
            text=body.csv,
            actor_id=me.user_id,
            now=utcnow(),
        )
        await audit.record(
            session,
            action="billing.reconciled",
            entity_type="reconciliation",
            entity_id=run.id,
            actor_user_id=me.user_id,
            meta={"matched": run.matched, "issues": run.issues},
        )
        return await _run_out(session, run, items=True)


@router.get("/admin/billing/reconciliations", response_model=list[ReconciliationRunOut])
async def reconciliations(me: Staff, session: DbSession) -> list[ReconciliationRunOut]:
    async with system_context(session):
        rows = await session.execute(
            select(ReconciliationRun).order_by(ReconciliationRun.created_at.desc()).limit(20)
        )
        return [await _run_out(session, r, items=False) for r in rows.scalars()]


@router.get("/admin/billing/reconciliations/{run_id}", response_model=ReconciliationRunOut)
async def reconciliation_run(run_id: UUID, me: Staff, session: DbSession) -> ReconciliationRunOut:
    async with system_context(session):
        run = await session.get(ReconciliationRun, run_id)
        if run is None:
            raise NotFound("reconciliation.not_found")
        return await _run_out(session, run, items=True)


@router.post(
    "/admin/billing/reconciliation-items/{item_id}/resolve", response_model=ReconciliationItemOut
)
async def resolve_item(
    item_id: UUID, body: ReconciliationNoteIn, me: Staff, session: DbSession
) -> ReconciliationItemOut:
    """Record what was done about a difference. This changes no books."""
    async with system_context(session):
        item = await session.get(ReconciliationItem, item_id, with_for_update=True)
        if item is None:
            raise NotFound("reconciliation.not_found")
        if item.resolved_at:
            raise AppError("reconciliation.already_resolved", status=409, title="Already closed")
        item.note, item.resolved_by, item.resolved_at = body.note.strip(), me.user_id, utcnow()
        await session.flush()
        return ReconciliationItemOut.model_validate(item, from_attributes=True)


@router.get("/admin/billing/books", response_model=list[BookCheckOut])
async def book_checks(me: Staff, session: DbSession) -> list[BookCheckOut]:
    async with system_context(session):
        return [
            BookCheckOut(check=c, expected=e, actual=a, ok=e == a)
            for c, e, a in await reconciliation.books(session)
        ]
