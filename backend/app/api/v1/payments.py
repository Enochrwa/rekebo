"""Paying an invoice through a payment provider (S16, ADR-0035): shop, provider and staff."""

from datetime import timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import BusinessPrincipal, StaffPrincipal, require_membership, require_permission
from app.api.v1.billing import IdemKey, PaymentOut, payment_out
from app.core.clock import utcnow
from app.core.errors import AppError, Forbidden, NotFound, TooManyRequests
from app.core.idempotency import begin_idempotent
from app.core.payments import (
    BadEvent,
    BadSignature,
    CollectionRequest,
    CollectionResult,
    PaymentProvider,
    ProviderUnavailable,
)
from app.core.phone import normalise_phone
from app.db.rls import system_context
from app.db.session import DbSession, get_sessionmaker
from app.modules.audit import service as audit
from app.modules.billing.service import subscriptions as billing
from app.modules.businesses import service as businesses
from app.modules.identity import service as identity
from app.modules.payments import service as payments
from app.workers import billing as flows
from app.workers import payments as collection

router = APIRouter(tags=["payments"])

Readers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Owner = Annotated[BusinessPrincipal, Depends(require_membership("owner"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("billing.manage"))]


def _provider(request: Request) -> PaymentProvider:
    provider: PaymentProvider | None = request.app.state.payments
    if provider is None:
        raise AppError("payment.unavailable", status=409, title="Online payment is not available")
    return provider


Provider = Annotated[PaymentProvider, Depends(_provider)]


class PayIn(BaseModel):
    # The number that will be asked to approve. Defaults to the owner's own sign-in number.
    phone: str | None = Field(default=None, max_length=32)


class AdminPaymentOut(PaymentOut):
    business_id: UUID
    business_name: str
    provider: str
    provider_ref: str | None
    received: int | None
    fee: int
    resolution_ref: str | None


class ResolveIn(BaseModel):
    action: Literal["apply", "refunded"]
    refund_ref: str | None = Field(default=None, min_length=4, max_length=40)


async def _out(session: AsyncSession, intent_id: UUID) -> PaymentOut:
    intent = await payments.get(session, intent_id)
    invoice = await billing.invoice(session, intent.invoice_id)
    return payment_out(intent, invoice.reference)


@router.post(
    "/businesses/{business_id}/invoices/{invoice_id}/payments",
    response_model=PaymentOut,
    status_code=201,
)
async def start_payment(
    business_id: UUID,
    invoice_id: UUID,
    body: PayIn,
    request: Request,
    me: Owner,
    session: DbSession,
    provider: Provider,
    key: IdemKey,
) -> Any:
    """Ask the provider to send an approval prompt to the payer's phone."""
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"user:{me.user_id}",
        fingerprint=f"collect:{invoice_id}:{body.phone or ''}",
    )
    if handle.replay:
        return handle.replay.body
    settings = request.app.state.settings
    raw = body.phone or await identity.phone_of(session, me.user_id)
    phone = normalise_phone(raw) if raw else None
    if phone is None or not phone.startswith("+250"):
        raise AppError("payment.phone_invalid", status=422, title="Enter a Rwandan mobile number")
    now = utcnow()
    async with system_context(session):
        invoice = await billing.invoice_for_update(session, invoice_id, business_id=business_id)
        if invoice.status != "open":
            raise AppError(
                "billing.invoice_state", status=409, title="This invoice is not waiting for payment"
            )
        await payments.require_not_in_flight(session, invoice.id)
        # A prompt lands on someone's phone: a shop may not send an unlimited number of them.
        since = now - timedelta(hours=1)
        if await payments.recent_count(session, business_id, since=since) >= (
            settings.psp_hourly_limit
        ):
            raise TooManyRequests("payment.limit_reached", retry_after=3600)
        intent = await payments.create(
            session,
            business_id=business_id,
            invoice_id=invoice.id,
            provider=provider.name,
            amount=invoice.amount,
            currency=invoice.currency,
            phone_last4=phone[-4:],
            initiated_by=me.user_id,
            ttl=timedelta(seconds=settings.psp_intent_ttl_seconds),
            now=now,
        )
        await audit.record(
            session,
            action="billing.collection_started",
            entity_type="invoice",
            entity_id=invoice.id,
            actor_user_id=me.user_id,
        )
        intent_id = intent.id
        ask = CollectionRequest(
            reference=intent.reference,
            amount=intent.amount,
            currency=intent.currency,
            phone=phone,
            description=f"Rekebo {invoice.reference}",
        )
    # The attempt is on record before the provider hears of it, and no lock is held meanwhile.
    await session.commit()
    try:
        result: CollectionResult | None = await provider.collect(ask)
    except ProviderUnavailable:
        result = None  # unknown outcome: the status check will find out
    async with system_context(session):
        if result is not None:
            await collection.record_collection(session, intent_id, result, now=utcnow())
        out = await _out(session, intent_id)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.post("/businesses/{business_id}/payments/{payment_id}/check", response_model=PaymentOut)
async def check_payment(
    business_id: UUID, payment_id: UUID, me: Readers, session: DbSession, request: Request
) -> PaymentOut:
    """The state of one attempt, asking the provider first if it is still open and due."""
    async with system_context(session):
        intent = await payments.get(session, payment_id, business_id=business_id)
        now = utcnow()
        # Screens poll this: never ask the provider more often than every few seconds.
        due = intent.status in payments.OPEN and (now - intent.updated_at).total_seconds() >= 3
    provider: PaymentProvider | None = request.app.state.payments
    if due and provider is not None:
        await session.commit()
        await collection.check(get_sessionmaker(), provider, payment_id)
    async with system_context(session):
        return await _out(session, payment_id)


# --- the provider -------------------------------------------------------------------------------


@router.post("/webhooks/psp/{provider_name}", status_code=200, tags=["webhooks"])
async def psp_events(provider_name: str, request: Request, session: DbSession) -> Response:
    """Verify, store, and answer at once; the worker does the rest (api-design §5)."""
    provider: PaymentProvider | None = request.app.state.payments
    if provider is None or provider.name != provider_name:
        raise NotFound("webhook.disabled")
    body = await request.body()
    if len(body) > 16_384:
        raise AppError("webhook.too_large", status=413, title="Payload too large")
    try:
        event = provider.parse_event(dict(request.headers), body)
    except BadSignature as exc:
        raise Forbidden("webhook.bad_signature") from exc
    except BadEvent as exc:
        raise AppError("webhook.malformed", status=400, title="Malformed payload") from exc
    async with system_context(session):
        row_id = await payments.record_event(
            session, provider=provider.name, event=event, now=utcnow()
        )
        if row_id is not None:
            await collection.queue_event(session, row_id)
    return Response(status_code=200)


# --- staff --------------------------------------------------------------------------------------


async def _admin_out(session: AsyncSession, intent_id: UUID) -> AdminPaymentOut:
    intent = await payments.get(session, intent_id)
    invoice = await billing.invoice(session, intent.invoice_id)
    shop = await businesses.get_business(session, intent.business_id)
    return AdminPaymentOut(
        **payment_out(intent, invoice.reference).model_dump(),
        business_id=intent.business_id,
        business_name=shop.name,
        provider=intent.provider,
        provider_ref=intent.provider_ref,
        received=intent.received,
        fee=intent.fee,
        resolution_ref=intent.resolution_ref,
    )


@router.get("/admin/billing/payments", response_model=list[AdminPaymentOut])
async def admin_payments(
    me: Staff,
    session: DbSession,
    status: Annotated[
        Literal["review", "pending", "created", "succeeded", "failed", "expired"], Query()
    ] = "review",
) -> list[AdminPaymentOut]:
    async with system_context(session):
        return [await _admin_out(session, i.id) for i in await payments.by_status(session, status)]


@router.post("/admin/billing/payments/{payment_id}/check", response_model=AdminPaymentOut)
async def admin_check(
    payment_id: UUID, me: Staff, session: DbSession, provider: Provider
) -> AdminPaymentOut:
    async with system_context(session):
        await payments.get(session, payment_id)  # 404 before anything else
    await session.commit()
    await collection.check(get_sessionmaker(), provider, payment_id)
    async with system_context(session):
        return await _admin_out(session, payment_id)


@router.post("/admin/billing/payments/{payment_id}/resolve", response_model=AdminPaymentOut)
async def resolve_payment(
    payment_id: UUID, body: ResolveIn, me: Staff, session: DbSession
) -> AdminPaymentOut:
    """Money that arrived but could not be applied: use it for the invoice, or record a refund."""
    if body.action == "refunded" and not body.refund_ref:
        raise AppError(
            "payment.refund_ref_required", status=422, title="Give the refund transaction ID"
        )
    async with system_context(session):
        intent = await payments.get(session, payment_id)
        await flows.shop_context(session, intent.business_id)
        if await businesses.get_membership(
            session, user_id=me.user_id, business_id=intent.business_id
        ):
            raise AppError("billing.own_shop", status=403, title="Someone else must decide this")
        await collection.resolve(
            session,
            payment_id,
            action=body.action,
            refund_ref=body.refund_ref if body.action == "refunded" else None,
            actor_id=me.user_id,
            now=utcnow(),
        )
        await audit.record(
            session,
            action="billing.payment_resolved",
            entity_type="payment",
            entity_id=payment_id,
            actor_user_id=me.user_id,
            meta={"action": body.action},
        )
        return await _admin_out(session, payment_id)
