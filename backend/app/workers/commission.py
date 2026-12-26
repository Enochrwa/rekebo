"""Commission composition (S18, ADR-0037): joins quotes, repairs, disputes and the money rows.

Commission is taken from the part of a deposit that is released to a shop, never from a refund,
and only for jobs the quote snapshot attributes to Rekebo. Functions expect the system context."""

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.core.metrics import registry as metrics
from app.modules.disputes import service as disputes
from app.modules.payments.service import commission as rows
from app.modules.payments.service import commission_rules as rules
from app.modules.payments.service.holds import ReconciliationItem, ReconciliationRun
from app.modules.quotes import service as quotes
from app.modules.quotes.service import pure
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets
from app.workers import reconciliation

log = structlog.get_logger()
KIGALI = ZoneInfo("Africa/Kigali")
AUDIT_DAYS = 400
AUDIT_LIMIT = 2000


# --- terms ----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Terms:
    bps: int  # what a deposit asked for now would carry
    basis: str
    attribution: str
    accepted: bool  # the shop accepted the current wording and rate


async def terms_for(
    session: AsyncSession, *, business_id: UUID, ticket_id: UUID, settings: Settings
) -> Terms:
    ticket = await tickets.load_for_worker(session, ticket_id)
    assert ticket is not None
    snapshot = await quotes.snapshot(session, ticket.snapshot_id)
    assert snapshot is not None
    accepted = (
        await rows.accepted(
            session, business_id, version=rules.TERMS_VERSION, rate_bps=settings.commission_bps
        )
        is not None
    )

    def of(bps: int, basis: str) -> Terms:
        return Terms(bps, basis, snapshot.attribution, accepted)

    if not settings.commission_enabled:
        return of(0, "switched_off")
    if snapshot.attribution != "platform":
        return of(0, snapshot.attribution_basis)
    if await rows.waived(session, ticket_id):
        return of(0, "waived")
    return of(settings.commission_bps, snapshot.attribution_basis)


# --- payout reports -------------------------------------------------------------------------------


def month_window(month: str) -> tuple[datetime, datetime]:
    """[start, end) of 'YYYY-MM' in Kigali time."""
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", month):
        raise AppError("report.month_invalid", status=422, title="Pick a month")
    year, number = int(month[:4]), int(month[5:])
    start = datetime(year, number, 1, tzinfo=KIGALI)
    end = datetime(year + number // 12, number % 12 + 1, 1, tzinfo=KIGALI)
    return start, end


@dataclass
class Totals:
    gross: int = 0  # released from hold
    commission: int = 0
    rebated: int = 0  # commission given back
    refunded: int = 0  # returned to customers

    @property
    def net(self) -> int:
        """What reached the shop."""
        return self.gross - self.commission + self.rebated


@dataclass
class Report:
    month: str
    totals: Totals = field(default_factory=Totals)
    lines: list[rows.Movement] = field(default_factory=list)
    rebates: list[rows.CommissionRebate] = field(default_factory=list)


async def report(session: AsyncSession, *, month: str, business_id: UUID | None) -> Report:
    start, end = month_window(month)
    out = Report(month=month)
    out.lines = await rows.movements(session, business_id=business_id, start=start, end=end)
    out.rebates = await rows.rebates(session, business_id=business_id, start=start, end=end)
    for line in out.lines:
        if line.kind == "release":
            out.totals.gross += line.amount
            out.totals.commission += line.commission
        else:
            out.totals.refunded += line.amount
    out.totals.rebated = sum(r.amount for r in out.rebates)
    return out


CSV_HEADER = (
    "date",
    "type",
    "deposit",
    "transfer",
    "milestone",
    "amount",
    "commission",
    "net",
    "rate_percent",
    "basis",
    "currency",
)


def report_csv(data: Report) -> str:
    table: list[list[object]] = []
    for m in data.lines:
        release = m.kind == "release"
        table.append(
            [
                m.at.astimezone(KIGALI).date().isoformat(),
                m.kind,
                m.deposit_reference,
                m.reference,
                m.milestone,
                m.amount,
                m.commission,
                m.amount - m.commission if release else 0,
                f"{m.bps / 100:g}" if m.commission else "0",
                m.basis or "",
                m.currency,
            ]
        )
    for r in data.rebates:
        table.append(
            [
                r.created_at.astimezone(KIGALI).date().isoformat(),
                "commission_returned",
                "",
                r.provider_ref,
                "",
                r.amount,
                -r.amount,
                r.amount,
                "",
                "",
                r.currency,
            ]
        )
    return rules.to_csv(CSV_HEADER, table)


# --- challenges -----------------------------------------------------------------------------------


async def owed(session: AsyncSession, review: rows.CommissionReview) -> int:
    """Commission charged on an upheld repair and not yet given back."""
    if review.status != "upheld":
        return 0
    charged = sum(m.commission for m in await rows.movements(session, ticket_id=review.ticket_id))
    return max(0, charged - await rows.rebated(session, review.id))


# --- attribution audit ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    kind: str  # hash_mismatch | rule_mismatch | charged_shop_owned | overcharged
    severity: str  # 'fault' must be explained before the gate; 'check' wants a look
    business_id: UUID
    reference: str
    expected: str
    actual: str


@dataclass
class Audit:
    checked: int = 0
    findings: list[Finding] = field(default_factory=list)

    @property
    def faults(self) -> int:
        return sum(1 for f in self.findings if f.severity == "fault")


async def audit(session: AsyncSession, *, now: datetime) -> Audit:
    """Recheck each approval's hash and flag, then every commission ever charged."""
    out = Audit()
    since = now - timedelta(days=AUDIT_DAYS)
    for snap, walk_in, customer_ref in await quotes.audit_rows(
        session, since=since, limit=AUDIT_LIMIT
    ):
        out.checked += 1
        ref = str(snap.body.get("request", {}).get("public_code", snap.id))  # type: ignore[attr-defined]
        if pure.sha256(snap.body) != snap.sha256:
            out.findings.append(
                Finding("hash_mismatch", "fault", snap.business_id, ref, "signed", "altered")
            )
        facts = await requests.facts(session, snap.request_id)
        if facts is None:
            continue
        window = snap.approved_at - pure.REPEAT_WINDOW
        if snap.attribution_basis == "repeat_customer_12m":  # written before S18
            repeat = await quotes.legacy_repeat(
                session,
                customer_ref=customer_ref,
                business_id=snap.business_id,
                since=window,
                before=snap.approved_at,
            )
        else:
            repeat = await tickets.completed_with_shop(
                session,
                customer_ref=customer_ref,
                business_id=snap.business_id,
                since=window,
                before=snap.approved_at,
            )
        expected = pure.attribute(
            walk_in=walk_in,
            repeat_customer=repeat,
            request_created_at=facts.created_at,
            approved_at=snap.approved_at,
        )
        if expected.flag != snap.attribution:
            # A guest who signed in later can bring history nobody knew at approval: look first.
            out.findings.append(
                Finding(
                    "rule_mismatch", "check", snap.business_id, ref, expected.flag, snap.attribution
                )
            )
    for move in await rows.movements(session, charged_only=True):
        ticket = await tickets.load_for_worker(session, move.ticket_id)
        charged_on = await quotes.snapshot(session, ticket.snapshot_id) if ticket else None
        if charged_on is None or charged_on.attribution != "platform":
            out.findings.append(
                Finding(
                    "charged_shop_owned",
                    "fault",
                    move.business_id,
                    move.reference,
                    "0",
                    str(move.commission),
                )
            )
        limit = move.amount * move.bps // 10_000 + 1  # running-total rounding may add one franc
        if move.commission > limit:
            out.findings.append(
                Finding(
                    "overcharged",
                    "fault",
                    move.business_id,
                    move.reference,
                    str(limit),
                    str(move.commission),
                )
            )
    return out


async def report_audit(session: AsyncSession, *, now: datetime) -> None:
    """Hourly: shout about anything that means money was charged wrongly."""
    result = await audit(session, now=now)
    for finding in result.findings:
        if finding.severity == "fault":
            metrics.inc("rekebo_attribution_faults_total", kind=finding.kind)
            log.error("attribution_fault", kind=finding.kind, reference=finding.reference)


# --- the Stage 6 gate -----------------------------------------------------------------------------


@dataclass(frozen=True)
class GateCheck:
    key: str
    status: str  # pass | fail | not_enough_data
    value: float | None = None
    target: float | None = None
    sample: int | None = None


async def stage_gate(
    session: AsyncSession, *, settings: Settings, now: datetime
) -> list[GateCheck]:
    """What must be true to call Stage 6 (payments) proven. A person still decides."""
    collected = finished = paid = disputed = 0
    for ticket_id in await rows.funded_tickets(session):
        ticket = await tickets.load_for_worker(session, ticket_id)
        if ticket is None:
            continue
        paid += 1
        if ticket.status in ("collected", "cancelled"):
            finished += 1
            collected += ticket.status == "collected"
        if any(d.outcome != "withdrawn" for d in await disputes.for_ticket(session, ticket_id)):
            disputed += 1
    completion = round(collected * 100 / finished, 1) if finished else None
    dispute_rate = round(disputed * 100 / paid, 1) if paid else None

    def flag(key: str, ok: bool, value: float | None = None) -> GateCheck:
        return GateCheck(key, "pass" if ok else "fail", value)

    books = await reconciliation.books(session)
    mismatched = sum(1 for _, expected, actual in books if expected != actual)
    last_run = (
        await session.execute(
            select(ReconciliationRun.created_at)
            .order_by(ReconciliationRun.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    open_items = len(
        (
            await session.execute(
                select(ReconciliationItem.id).where(ReconciliationItem.resolved_at.is_(None))
            )
        ).all()
    )
    stuck = await rows.stuck_count(session)
    faults = (await audit(session, now=now)).faults
    return [
        GateCheck(
            "completion",
            rules.gate_status(sample=finished, percent=completion, above=True),
            completion,
            rules.GATE_COMPLETION_PERCENT,
            finished,
        ),
        GateCheck(
            "disputes",
            rules.gate_status(sample=paid, percent=dispute_rate, above=False),
            dispute_rate,
            rules.GATE_DISPUTE_PERCENT,
            paid,
        ),
        flag("books", mismatched == 0, mismatched),
        flag(
            "reconciled",
            last_run is not None and now - last_run <= timedelta(days=7) and open_items == 0,
            open_items,
        ),
        flag("stuck_money", stuck == 0, stuck),
        flag("attribution", faults == 0, faults),
        flag("real_provider", settings.psp_provider not in ("none", "sandbox")),
    ]
