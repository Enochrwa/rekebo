"""Plans, subscriptions, manual mobile-money invoices and the guarantee (S13)."""

from datetime import datetime, timedelta
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import BusinessPrincipal, StaffPrincipal, require_membership, require_permission
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound
from app.core.idempotency import begin_idempotent
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.billing import service as entitlements
from app.modules.billing.service import subscriptions as billing
from app.modules.businesses import service as businesses
from app.modules.ledger import service as ledger
from app.workers import billing as flows

router = APIRouter(tags=["billing"])

Readers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Owner = Annotated[BusinessPrincipal, Depends(require_membership("owner"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("billing.manage"))]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]


class PlanOut(BaseModel):
    code: str
    price: int
    currency: str
    on_sale: bool
    capabilities: dict[str, int | bool | None]


class InvoiceOut(BaseModel):
    id: UUID
    reference: str
    plan_code: str
    months: int
    amount: int
    currency: str
    status: Literal["open", "submitted", "paid", "void"]
    due_at: datetime
    created_at: datetime
    momo_txn_id: str | None
    reject_reason: str | None


class SubscriptionOut(BaseModel):
    plan_code: str
    status: Literal["active", "past_due", "ended"]
    period_end: datetime
    cancel_at_period_end: bool


class ProofOut(BaseModel):
    enquiries: int
    needed: int
    unlocked: bool
    monthly_target: int


class WindowOut(BaseModel):
    starts_at: datetime
    ends_at: datetime
    target: int
    enquiries: int | None
    status: Literal["pending", "met", "credited"]


class PayToOut(BaseModel):
    momo_pay_code: str
    account_name: str


class BillingOut(BaseModel):
    plan_code: str
    pilot_ends_at: datetime | None
    subscription: SubscriptionOut | None
    proof: ProofOut
    pay_to: PayToOut
    open_invoice: InvoiceOut | None
    invoices: list[InvoiceOut]
    guarantee_months: list[WindowOut]


class InvoiceIn(BaseModel):
    plan_code: str = Field(max_length=40)
    months: Literal[1, 3, 12] = 1


class PaymentIn(BaseModel):
    momo_txn_id: str = Field(min_length=6, max_length=60)


class CancelIn(BaseModel):
    cancel: bool


class AdminInvoiceOut(InvoiceOut):
    business_id: UUID
    business_name: str


class ConfirmIn(BaseModel):
    amount_received: int = Field(ge=1)


class RejectIn(BaseModel):
    reason: Literal["not_found", "amount_mismatch", "duplicate", "other"]


class SettingsBody(BaseModel):
    unlock_enquiries: int = Field(ge=0, le=100)
    monthly_guarantee: int = Field(ge=0, le=100)
    invoice_due_days: int = Field(ge=1, le=60)
    grace_days: int = Field(ge=0, le=60)
    momo_pay_code: str = Field(max_length=20, pattern=r"^[0-9*#]*$")
    momo_account_name: str = Field(max_length=80)


class OfferIn(BaseModel):
    price: int = Field(ge=0, le=10_000_000)
    is_active: bool


class EndPilotIn(BaseModel):
    notice_days: int = Field(ge=14, le=365)


class BalanceOut(BaseModel):
    account: str
    currency: str
    balance: int


async def _codes(session: AsyncSession) -> dict[UUID, str]:
    return {p.id: p.code for p in await billing.plans(session)}


def _invoice(row: Any, codes: dict[UUID, str]) -> dict[str, Any]:
    fields = (
        "id reference months amount currency status due_at created_at momo_txn_id reject_reason"
    )
    return {**{f: getattr(row, f) for f in fields.split()}, "plan_code": codes[row.plan_id]}


async def _plan_out(session: AsyncSession, plan: Any) -> PlanOut:
    return PlanOut(
        code=plan.code,
        price=plan.price,
        currency=plan.currency,
        on_sale=plan.is_active,
        capabilities=await entitlements.capabilities(session, plan_id=plan.id),
    )


async def _overview(session: AsyncSession, business_id: UUID) -> BillingOut:
    """Inside the system context."""
    now = utcnow()
    codes = await _codes(session)
    count, needed, unlocked = await flows.proof_progress(session, business_id, now=now)
    shop = await businesses.get_business(session, business_id)
    cfg = await billing.settings(session)
    account = await billing.account(session, business_id)
    sub = await billing.subscription(session, business_id)
    pending = await billing.unpaid(session, business_id)
    return BillingOut(
        plan_code=codes[shop.plan_id],
        pilot_ends_at=account.pilot_ends_at,
        subscription=SubscriptionOut(
            plan_code=codes[sub.plan_id],
            status=sub.status,
            period_end=sub.period_end,
            cancel_at_period_end=sub.cancel_at_period_end,
        )
        if sub
        else None,
        proof=ProofOut(
            enquiries=count,
            needed=needed,
            unlocked=unlocked,
            monthly_target=cfg.monthly_guarantee,
        ),
        pay_to=PayToOut(momo_pay_code=cfg.momo_pay_code, account_name=cfg.momo_account_name),
        open_invoice=InvoiceOut(**_invoice(pending, codes)) if pending else None,
        invoices=[
            InvoiceOut(**_invoice(i, codes)) for i in await billing.invoices(session, business_id)
        ],
        guarantee_months=[
            WindowOut.model_validate(w, from_attributes=True)
            for w in await billing.windows(session, business_id)
        ],
    )


@router.get("/plans", response_model=list[PlanOut])
async def list_plans(session: DbSession, response: Response) -> list[PlanOut]:
    """Public price list: what is on sale, plus the free tier."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return [
        await _plan_out(session, p)
        for p in await billing.plans(session)
        if p.code == "free" or (p.is_active and p.price > 0)
    ]


@router.get("/businesses/{business_id}/subscription", response_model=BillingOut)
async def get_billing(business_id: UUID, me: Readers, session: DbSession) -> BillingOut:
    async with system_context(session):
        return await _overview(session, business_id)


@router.post("/businesses/{business_id}/invoices", response_model=BillingOut, status_code=201)
async def create_invoice(
    business_id: UUID, body: InvoiceIn, me: Owner, session: DbSession, key: IdemKey
) -> Any:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"user:{me.user_id}",
        fingerprint=f"invoice:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        return handle.replay.body
    now = utcnow()
    async with system_context(session):
        count, needed, unlocked = await flows.proof_progress(session, business_id, now=now)
        if not unlocked:
            raise AppError(
                "billing.proof_not_met",
                status=409,
                title="Nothing to pay yet",
                extra={"enquiries": count, "needed": needed},
            )
        plan = await billing.plan_named(session, body.plan_code)
        invoice = await billing.create_invoice(
            session, business_id=business_id, plan=plan, months=body.months, now=now
        )
        await audit.record(
            session,
            action="billing.invoice_created",
            entity_type="invoice",
            entity_id=invoice.id,
            actor_user_id=me.user_id,
        )
        out = await _overview(session, business_id)
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.post("/businesses/{business_id}/invoices/{invoice_id}/payment", response_model=BillingOut)
async def submit_payment(
    business_id: UUID,
    invoice_id: UUID,
    body: PaymentIn,
    me: Owner,
    session: DbSession,
    key: IdemKey,
) -> Any:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"user:{me.user_id}",
        fingerprint=f"payment:{invoice_id}:{body.momo_txn_id}",
    )
    if handle.replay:
        return handle.replay.body
    async with system_context(session):
        invoice = await billing.invoice_for_update(session, invoice_id, business_id=business_id)
        await billing.submit_payment(session, invoice, momo_txn_id=body.momo_txn_id, now=utcnow())
        await audit.record(
            session,
            action="billing.payment_submitted",
            entity_type="invoice",
            entity_id=invoice.id,
            actor_user_id=me.user_id,
        )
        out = await _overview(session, business_id)
    await handle.complete(200, out.model_dump(mode="json"))
    return out


@router.post("/businesses/{business_id}/invoices/{invoice_id}/cancel", response_model=BillingOut)
async def cancel_invoice(
    business_id: UUID, invoice_id: UUID, me: Owner, session: DbSession
) -> BillingOut:
    async with system_context(session):
        invoice = await billing.invoice_for_update(session, invoice_id, business_id=business_id)
        if invoice.status != "void":  # repeating a cancel is harmless
            await billing.void(session, invoice, now=utcnow())
        return await _overview(session, business_id)


@router.put("/businesses/{business_id}/subscription/cancellation", response_model=BillingOut)
async def set_cancellation(
    business_id: UUID, body: CancelIn, me: Owner, session: DbSession
) -> BillingOut:
    async with system_context(session):
        sub = await billing.subscription(session, business_id)
        if sub is None or sub.status == "ended":
            raise NotFound("billing.no_subscription")
        sub.cancel_at_period_end = body.cancel
        pending = await billing.unpaid(session, business_id)
        if body.cancel and pending is not None and pending.status == "open":
            await billing.void(session, pending, now=utcnow())
        await audit.record(
            session,
            action="billing.cancellation_set",
            entity_type="subscription",
            entity_id=sub.id,
            actor_user_id=me.user_id,
        )
        return await _overview(session, business_id)


# --- staff --------------------------------------------------------------------------------------


@router.get("/admin/billing/invoices", response_model=list[AdminInvoiceOut])
async def admin_invoices(
    me: Staff,
    session: DbSession,
    status: Annotated[Literal["open", "submitted", "paid", "void"], Query()] = "submitted",
) -> list[AdminInvoiceOut]:
    async with system_context(session):
        codes = await _codes(session)
        out = []
        for row in await billing.invoices_by_status(session, status):
            shop = await businesses.get_business(session, row.business_id)
            out.append(
                AdminInvoiceOut(
                    **_invoice(row, codes), business_id=row.business_id, business_name=shop.name
                )
            )
        return out


async def _decidable(session: AsyncSession, me: StaffPrincipal, invoice_id: UUID) -> Any:
    invoice = await billing.invoice_for_update(session, invoice_id)
    await flows.shop_context(session, invoice.business_id)
    if await businesses.get_membership(
        session, user_id=me.user_id, business_id=invoice.business_id
    ):
        raise AppError("billing.own_shop", status=403, title="Someone else must decide this")
    return invoice


@router.post("/admin/billing/invoices/{invoice_id}/confirm", status_code=204)
async def confirm_payment(invoice_id: UUID, body: ConfirmIn, me: Staff, session: DbSession) -> None:
    now = utcnow()
    async with system_context(session):
        invoice = await _decidable(session, me, invoice_id)
        if invoice.status == "paid":
            return
        sub = await billing.confirm(
            session, invoice, amount_received=body.amount_received, actor_id=me.user_id, now=now
        )
        await flows.apply_plan_id(session, invoice.business_id, sub.plan_id)
        (await billing.account(session, invoice.business_id)).pilot_ends_at = None
        await flows.notify(
            session,
            invoice.business_id,
            "billing.payment_confirmed",
            dedupe=str(invoice.id),
            amount=invoice.amount,
        )
        await audit.record(
            session,
            action="billing.payment_confirmed",
            entity_type="invoice",
            entity_id=invoice.id,
            actor_user_id=me.user_id,
            meta={"amount": invoice.amount},
        )


@router.post("/admin/billing/invoices/{invoice_id}/reject", status_code=204)
async def reject_payment(invoice_id: UUID, body: RejectIn, me: Staff, session: DbSession) -> None:
    async with system_context(session):
        invoice = await _decidable(session, me, invoice_id)
        txn = invoice.momo_txn_id
        await billing.reject(session, invoice, reason=body.reason, actor_id=me.user_id)
        await flows.notify(
            session,
            invoice.business_id,
            "billing.payment_rejected",
            dedupe=f"{invoice.id}:{txn}",
        )
        await audit.record(
            session,
            action="billing.payment_rejected",
            entity_type="invoice",
            entity_id=invoice.id,
            actor_user_id=me.user_id,
            meta={"reason": body.reason},
        )


@router.get("/admin/billing/settings", response_model=SettingsBody)
async def get_settings(me: Staff, session: DbSession) -> SettingsBody:
    return SettingsBody.model_validate(await billing.settings(session), from_attributes=True)


@router.put("/admin/billing/settings", response_model=SettingsBody)
async def put_settings(body: SettingsBody, me: Staff, session: DbSession) -> SettingsBody:
    async with system_context(session):
        row = await billing.settings(session)
        for field, value in body.model_dump().items():
            setattr(row, field, value)
        await audit.record(
            session,
            action="billing.settings_changed",
            entity_type="billing_settings",
            entity_id=row.id,
            actor_user_id=me.user_id,
        )
    return body


@router.get("/admin/billing/plans", response_model=list[PlanOut])
async def admin_plans(me: Staff, session: DbSession) -> list[PlanOut]:
    return [await _plan_out(session, p) for p in await billing.plans(session)]


@router.put("/admin/billing/plans/{code}", response_model=PlanOut)
async def put_offer(code: str, body: OfferIn, me: Staff, session: DbSession) -> PlanOut:
    async with system_context(session):
        plan = await billing.set_plan_offer(
            session, code=code, price=body.price, is_active=body.is_active
        )
        await audit.record(
            session,
            action="billing.plan_offer_changed",
            entity_type="plan",
            entity_id=plan.id,
            actor_user_id=me.user_id,
            meta={"price": body.price, "is_active": body.is_active},
        )
        return await _plan_out(session, plan)


@router.post("/admin/billing/shops/{business_id}/end-pilot", status_code=204)
async def end_pilot(business_id: UUID, body: EndPilotIn, me: Staff, session: DbSession) -> None:
    """Give a pilot shop notice. It moves to the free plan later, and only once proven."""
    ends = utcnow() + timedelta(days=body.notice_days)
    async with system_context(session):
        await flows.shop_context(session, business_id)
        shop = await businesses.get_business(session, business_id)
        if await entitlements.plan_code(session, plan_id=shop.plan_id) != "pilot":
            raise AppError("billing.not_pilot", status=409, title="This shop is not on the pilot")
        account = await billing.account(session, business_id)
        if account.pilot_ends_at is None:  # notice already given is never shortened or restarted
            account.pilot_ends_at = ends
            await flows.notify(
                session,
                business_id,
                "billing.pilot_ending",
                dedupe=str(business_id),
                date=ends.date().isoformat(),
            )
            await audit.record(
                session,
                action="billing.pilot_end_scheduled",
                entity_type="business",
                entity_id=business_id,
                actor_user_id=me.user_id,
            )


@router.get("/admin/billing/ledger", response_model=list[BalanceOut])
async def ledger_balance(me: Staff, session: DbSession) -> list[BalanceOut]:
    async with system_context(session):
        return [
            BalanceOut(account=a, currency=c, balance=b)
            for a, c, b in await ledger.trial_balance(session)
        ]
