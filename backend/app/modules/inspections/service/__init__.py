"""Cheki facade (Sprint 22, ADR-0041). Other modules import from here only.

Every table is written in the system context after the caller's right has been checked here.
Somebody who has no part in an inspection is told it does not exist. The customer pays the
inspector directly; the ledger records Rekebo's share as owed by the inspector."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.inspections.models import (
    Audit,
    Checklist,
    Complaint,
    Inspection,
    Inspector,
    Remittance,
    Report,
)
from app.modules.inspections.service import pure
from app.modules.ledger import service as ledger

CONDUCT_VERSION = 1
CERTIFIED_FOR = timedelta(days=365)
OPEN_FOR = timedelta(days=7)  # nobody took it
DO_WITHIN = timedelta(days=7)  # taken but not done
REPORT_VALID_FOR = timedelta(days=30)
COMPLAIN_WITHIN = timedelta(days=14)
STRIKE_WINDOW = timedelta(days=90)
STRIKES = 2  # failed audits, or upheld complaints, that suspend an inspector
MAX_OPEN_PER_PERSON = 5
MAX_ACTIVE_PER_INSPECTOR = 5
MAX_PHOTOS = 6
CODE_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


@dataclass(frozen=True)
class Terms:
    fee: int
    platform_bps: int
    max_owed: int

    @property
    def platform_fee(self) -> int:
        return self.fee * self.platform_bps // 10_000


@dataclass(frozen=True)
class Profile:
    display_name: str
    contact_phone: str
    bio: str
    experience_years: int
    district_id: UUID
    category_ids: list[UUID]
    accepting: bool = True


@dataclass(frozen=True)
class Subject:
    """What is to be inspected, as plain facts gathered by the composition layer."""

    subject: str  # 'listing' | 'device'
    listing_id: UUID | None
    device_id: UUID | None
    category_id: UUID
    title: str
    fingerprint: str


def fingerprint(*parts: object) -> str:
    raw = json.dumps(parts, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _code() -> str:
    """12 Crockford characters taken from the random tail of a UUIDv7 (60 bits)."""
    n = uuid7().int
    return "".join(CODE_ALPHABET[(n >> (5 * i)) & 31] for i in range(12))


def checklist_kind(slugs: Sequence[str]) -> str:
    """`slugs` is the category and its ancestors."""
    words = " ".join(slugs).lower()
    for kind, needles in (
        ("phone", ("phone", "tablet")),
        ("computer", ("computer", "laptop", "desktop")),
        ("tv", ("tv", "television")),
    ):
        if any(n in words for n in needles):
            return kind
    return "generic"


def is_certified(row: Inspector, now: datetime) -> bool:
    return row.status == "approved" and bool(row.certified_until and row.certified_until > now)


# --- checklists ---------------------------------------------------------------------------------


async def latest_checklists(session: AsyncSession) -> dict[str, Checklist]:
    async with system_context(session):
        rows = (await session.scalars(select(Checklist).order_by(Checklist.version))).all()
    return {r.kind: r for r in rows}


async def checklists_by_id(session: AsyncSession, ids: list[UUID]) -> dict[UUID, Checklist]:
    async with system_context(session):
        rows = await session.scalars(select(Checklist).where(Checklist.id.in_(ids)))
        return {r.id: r for r in rows.all()}


async def publish_checklist(
    session: AsyncSession, kind: str, items: list[dict[str, Any]]
) -> Checklist:
    """A new version. Jobs already booked keep the version they were booked with."""
    try:
        pure.validate_items(items)
    except pure.ChecklistError as exc:
        raise AppError("cheki.checklist_invalid", status=422, title="Invalid checklist") from exc
    current = (await latest_checklists(session)).get(kind)
    async with system_context(session):
        row = Checklist(kind=kind, version=(current.version if current else 0) + 1, items=items)
        session.add(row)
        await session.flush()
        await session.refresh(row)
    return row


# --- inspectors ---------------------------------------------------------------------------------


async def inspector_of(session: AsyncSession, user_id: UUID) -> Inspector | None:
    async with system_context(session):
        return await session.scalar(select(Inspector).where(Inspector.user_id == user_id))


async def require_inspector(session: AsyncSession, user_id: UUID) -> Inspector:
    row = await inspector_of(session, user_id)
    if row is None:
        raise NotFound("cheki.not_inspector")
    return row


async def apply(
    session: AsyncSession, user_id: UUID, profile: Profile, *, conduct_version: int, now: datetime
) -> Inspector:
    """Apply, or edit one's own profile. A rejected person who sends it again is re-queued."""
    if conduct_version != CONDUCT_VERSION:
        raise Conflict("cheki.conduct_outdated")
    row = await inspector_of(session, user_id)
    async with system_context(session):
        if row is None:
            row = Inspector(
                user_id=user_id,
                public_code=_code(),
                status="applied",
                conduct_version=conduct_version,
                conduct_accepted_at=now,
            )
            session.add(row)
        elif row.status == "rejected":
            row.status, row.status_note = "applied", ""
        elif row.status == "approved" and (
            row.display_name != profile.display_name
            or not set(profile.category_ids) <= set(row.category_ids)
        ):
            # Staff vouched for a name and for kinds of device: changing them needs a new look.
            row.status, row.status_note, row.certified_until = "applied", "", None
        row.conduct_version, row.conduct_accepted_at = conduct_version, now
        row.display_name, row.bio = profile.display_name, profile.bio
        row.contact_phone = profile.contact_phone
        row.experience_years, row.district_id = profile.experience_years, profile.district_id
        row.category_ids, row.accepting = list(profile.category_ids), profile.accepting
        row.updated_at = now
        await session.flush()
        await session.refresh(row)
    return row


async def inspectors(session: AsyncSession, *, status: str | None, limit: int) -> list[Inspector]:
    query = select(Inspector).order_by(Inspector.id.desc()).limit(limit)
    if status:
        query = query.where(Inspector.status == status)
    async with system_context(session):
        return list((await session.scalars(query)).all())


async def inspectors_by_id(session: AsyncSession, ids: list[UUID]) -> dict[UUID, Inspector]:
    async with system_context(session):
        rows = await session.scalars(select(Inspector).where(Inspector.id.in_(ids)))
        return {r.id: r for r in rows.all()}


async def candidates(session: AsyncSession, district_id: UUID, *, now: datetime) -> list[Inspector]:
    """Certified inspectors in a district who are taking work."""
    query = select(Inspector).where(
        Inspector.status == "approved",
        Inspector.certified_until > now,
        Inspector.accepting.is_(True),
        Inspector.district_id == district_id,
    )
    async with system_context(session):
        return list((await session.scalars(query.order_by(func.random()).limit(100))).all())


async def by_code(session: AsyncSession, code: str) -> Inspector:
    async with system_context(session):
        row = await session.scalar(select(Inspector).where(Inspector.public_code == code.upper()))
    if row is None:
        raise NotFound("cheki.not_found")
    return row


async def decide(
    session: AsyncSession,
    inspector_id: UUID,
    *,
    decision: str,
    note: str,
    staff_id: UUID,
    now: datetime,
) -> Inspector:
    async with system_context(session):
        row = await session.get(Inspector, inspector_id, with_for_update=True)
        if row is None:
            raise NotFound("cheki.not_found")
        if row.user_id == staff_id:
            raise Forbidden("cheki.own_application")
        allowed = {
            "approve": ("applied", "approved", "suspended"),  # approving again renews
            "reject": ("applied",),
            "suspend": ("approved",),
        }
        if row.status not in allowed[decision]:
            raise Conflict("cheki.wrong_state")
        row.status = {"approve": "approved", "reject": "rejected", "suspend": "suspended"}[decision]
        row.status_note, row.decided_by_user_id, row.updated_at = note, staff_id, now
        if decision == "approve":
            row.approved_at = row.approved_at or now
            row.certified_until = now + CERTIFIED_FOR
        else:
            await _release_all(session, row.id, now=now)
        await session.flush()
    return row


async def _release_all(session: AsyncSession, inspector_id: UUID, *, now: datetime) -> None:
    rows = await session.scalars(
        select(Inspection).where(
            Inspection.inspector_id == inspector_id, Inspection.status == "accepted"
        )
    )
    for job in rows.all():
        _release(job, now)


def _release(job: Inspection, now: datetime) -> None:
    job.status, job.inspector_id, job.accepted_at = "requested", None, None
    job.expires_at, job.updated_at = now + OPEN_FOR, now


async def owed(session: AsyncSession, ids: list[UUID]) -> dict[UUID, int]:
    async with system_context(session):
        return await ledger.inspector_balances(session, ids)


# --- jobs ---------------------------------------------------------------------------------------


async def book(
    session: AsyncSession,
    user_id: UUID,
    subject: Subject,
    *,
    district_id: UUID,
    contact_phone: str,
    note: str,
    checklist: Checklist,
    terms: Terms,
    now: datetime,
) -> Inspection:
    async with system_context(session):
        mine = select(Inspection).where(
            Inspection.requester_user_id == user_id,
            Inspection.status.in_(("requested", "accepted")),
        )
        rows = (await session.scalars(mine)).all()
        if any(
            (subject.listing_id and r.listing_id == subject.listing_id)
            or (subject.device_id and r.device_id == subject.device_id)
            for r in rows
        ):
            raise Conflict("cheki.already_booked")
        if len(rows) >= MAX_OPEN_PER_PERSON:
            raise Conflict("cheki.too_many_open")
        job = Inspection(
            requester_user_id=user_id,
            subject=subject.subject,
            listing_id=subject.listing_id,
            device_id=subject.device_id,
            subject_fingerprint=subject.fingerprint,
            category_id=subject.category_id,
            district_id=district_id,
            title=subject.title[:120],
            note=note,
            contact_phone=contact_phone,
            status="requested",
            checklist_id=checklist.id,
            fee=terms.fee,
            platform_fee=terms.platform_fee,
            expires_at=now + OPEN_FOR,
        )
        session.add(job)
        await session.flush()
        await session.refresh(job)
    return job


async def mine(session: AsyncSession, user_id: UUID, *, limit: int = 50) -> list[Inspection]:
    query = select(Inspection).where(Inspection.requester_user_id == user_id)
    async with system_context(session):
        rows = await session.scalars(query.order_by(Inspection.id.desc()).limit(limit))
        return list(rows.all())


async def view(session: AsyncSession, inspection_id: UUID, user_id: UUID) -> tuple[Inspection, str]:
    """The job and the caller's side of it: 'requester' or 'inspector'."""
    me = await inspector_of(session, user_id)
    async with system_context(session):
        job = await session.get(Inspection, inspection_id)
    if job is not None:
        if job.requester_user_id == user_id:
            return job, "requester"
        if me is not None and job.inspector_id == me.id:
            return job, "inspector"
    raise NotFound("cheki.not_found")


async def board(
    session: AsyncSession, inspector: Inspector, *, categories: list[UUID], now: datetime
) -> list[Inspection]:
    """Open jobs this inspector may take. Conflicts of interest are filtered by the caller."""
    if not is_certified(inspector, now) or not inspector.accepting:
        return []
    query = (
        select(Inspection)
        .where(
            Inspection.status == "requested",
            Inspection.district_id == inspector.district_id,
            Inspection.category_id.in_(categories),
            Inspection.expires_at > now,
            or_(
                Inspection.requester_user_id.is_(None),
                Inspection.requester_user_id != inspector.user_id,
            ),
        )
        .order_by(Inspection.id)
        .limit(50)
    )
    async with system_context(session):
        return list((await session.scalars(query)).all())


async def of_inspector(session: AsyncSession, inspector_id: UUID) -> list[Inspection]:
    query = select(Inspection).where(Inspection.inspector_id == inspector_id)
    async with system_context(session):
        rows = await session.scalars(query.order_by(Inspection.id.desc()).limit(100))
        return list(rows.all())


async def _job(session: AsyncSession, inspection_id: UUID) -> Inspection:
    """Locked. Caller holds the system context."""
    job = await session.get(Inspection, inspection_id, with_for_update=True)
    if job is None:
        raise NotFound("cheki.not_found")
    return job


async def accept(
    session: AsyncSession,
    inspector: Inspector,
    inspection_id: UUID,
    *,
    categories: list[UUID],
    max_owed: int,
    now: datetime,
) -> Inspection:
    if not is_certified(inspector, now):
        raise Forbidden("cheki.not_certified")
    if (await owed(session, [inspector.id])).get(inspector.id, 0) > max_owed:
        raise Conflict("cheki.fees_owed")
    async with system_context(session):
        # One lock per inspector, so two taps cannot pass the limit together.
        await session.get(Inspector, inspector.id, with_for_update=True)
        active = await session.scalar(
            select(func.count())
            .select_from(Inspection)
            .where(Inspection.inspector_id == inspector.id, Inspection.status == "accepted")
        )
        if (active or 0) >= MAX_ACTIVE_PER_INSPECTOR:
            raise Conflict("cheki.too_many_jobs")
        job = await _job(session, inspection_id)
        if job.status != "requested" or job.expires_at <= now:
            raise Conflict("cheki.taken")
        if job.district_id != inspector.district_id or job.category_id not in categories:
            raise NotFound("cheki.not_found")
        if job.requester_user_id == inspector.user_id:
            raise Conflict("cheki.conflict_of_interest")
        job.status, job.inspector_id = "accepted", inspector.id
        job.accepted_at, job.updated_at = now, now
        await session.flush()
    return job


async def release(
    session: AsyncSession, inspector: Inspector, inspection_id: UUID, *, now: datetime
) -> Inspection:
    async with system_context(session):
        job = await _job(session, inspection_id)
        if job.inspector_id != inspector.id:
            raise NotFound("cheki.not_found")
        if job.status != "accepted":
            raise Conflict("cheki.wrong_state")
        _release(job, now)
        await session.flush()
    return job


async def cancel(
    session: AsyncSession, user_id: UUID, inspection_id: UUID, *, now: datetime
) -> tuple[Inspection, UUID | None]:
    async with system_context(session):
        job = await _job(session, inspection_id)
        if job.requester_user_id != user_id:
            raise NotFound("cheki.not_found")
        if job.status not in ("requested", "accepted"):
            raise Conflict("cheki.wrong_state")
        inspector_id = job.inspector_id
        job.status, job.updated_at = "cancelled", now
        await session.flush()
    return job, inspector_id


# --- reports and money --------------------------------------------------------------------------


async def submit(
    session: AsyncSession,
    inspector: Inspector,
    inspection_id: UUID,
    *,
    answers: dict[str, str],
    identity_match: bool,
    summary: str,
    payment_method: str,
    payment_ref: str,
    current_fingerprint: str | None,
    now: datetime,
    photo_ids: Sequence[UUID] = (),
) -> tuple[Inspection, Report]:
    """Writes the immutable report and books the fee split in the same transaction.
    `current_fingerprint` is what the subject looks like now; None means it is gone."""
    if inspector.status != "approved":
        raise Forbidden("cheki.not_certified")
    if payment_method == "momo" and not payment_ref:
        raise AppError("cheki.payment_ref_required", status=422, title="Payment reference needed")
    async with system_context(session):
        job = await _job(session, inspection_id)
        if job.inspector_id != inspector.id:
            raise NotFound("cheki.not_found")
        if job.status != "accepted":
            raise Conflict("cheki.wrong_state")
        checklist = await session.get(Checklist, job.checklist_id)
        assert checklist is not None
        try:
            grade, result = pure.outcome(checklist.items, answers, identity_match=identity_match)
        except pure.ChecklistError as exc:
            raise AppError("cheki.incomplete", status=422, title="Answer every item") from exc
        if current_fingerprint is None:
            raise Conflict("cheki.subject_gone")
        # What is certified is the device as described when the inspector finished.
        job.subject_fingerprint = current_fingerprint
        body = {
            "inspection": str(job.id),
            "inspector": inspector.public_code,
            "checklist": str(checklist.id),
            "answers": answers,
            "identity_match": identity_match,
            "grade": grade,
            "result": result,
            "summary": summary,
            "subject": current_fingerprint,
            "at": now.isoformat(),
        }
        if photo_ids:  # absent when there are none, so earlier hashes still recompute
            body["photos"] = [str(i) for i in photo_ids]
        report = Report(
            inspection_id=job.id,
            inspector_id=inspector.id,
            public_code=_code(),
            answers=answers,
            identity_match=identity_match,
            grade=grade,
            result=result,
            summary=summary,
            sha256=bytes.fromhex(fingerprint(body)),
            photo_media_ids=list(photo_ids),
            created_at=now,
        )
        session.add(report)
        job.status, job.completed_at, job.updated_at = "completed", now, now
        job.payment_method, job.payment_ref = payment_method, payment_ref or None
        await session.flush()
        await _book_split(session, job, inspector.id, reverse=False, now=now)
    return job, report


async def _book_split(
    session: AsyncSession, job: Inspection, inspector_id: UUID, *, reverse: bool, now: datetime
) -> None:
    """Two balanced postings per inspection: what Rekebo is owed, and what the inspector kept."""
    there, back = ("credit", "debit") if reverse else ("debit", "credit")
    suffix = "_void" if reverse else ""
    for ref, amount, lines in (
        (
            "cheki_fee",
            job.platform_fee,
            [
                ledger.Line("inspector_receivable", there, inspector_id=inspector_id),
                ledger.Line("inspection_revenue", back),
            ],
        ),
        (
            "cheki_share",
            job.fee - job.platform_fee,
            [
                ledger.Line("cheki_paid_direct", there, inspector_id=inspector_id),
                ledger.Line("cheki_inspector_share", back, inspector_id=inspector_id),
            ],
        ),
    ):
        if amount > 0:
            await ledger.post(
                session,
                lines=lines,
                amount=amount,
                currency=job.currency,
                ref_type=ref + suffix,
                ref_id=job.id,
                now=now,
            )


async def remit(
    session: AsyncSession,
    inspector_id: UUID,
    *,
    amount: int,
    reference: str,
    staff_id: UUID,
    currency: str,
    now: datetime,
) -> Remittance:
    """Staff saw the inspector's payment of Rekebo's share on the statement."""
    async with system_context(session):
        inspector = await session.get(Inspector, inspector_id, with_for_update=True)
        if inspector is None:
            raise NotFound("cheki.not_found")
        if inspector.user_id == staff_id:
            raise Forbidden("cheki.own_application")
        if await session.scalar(select(Remittance.id).where(Remittance.reference == reference)):
            raise Conflict("cheki.reference_used")
        balance = (await ledger.inspector_balances(session, [inspector_id])).get(inspector_id, 0)
        if amount > balance:
            raise Conflict("cheki.more_than_owed")
        row = Remittance(
            inspector_id=inspector_id,
            amount=amount,
            currency=currency,
            reference=reference,
            recorded_by_user_id=staff_id,
            created_at=now,
        )
        session.add(row)
        await session.flush()
        await ledger.post(
            session,
            lines=[
                ledger.Line("momo_clearing", "debit"),
                ledger.Line("inspector_receivable", "credit", inspector_id=inspector_id),
            ],
            amount=amount,
            currency=currency,
            ref_type="cheki_remit",
            ref_id=row.id,
            now=now,
        )
    return row


async def reports_of(session: AsyncSession, inspection_ids: list[UUID]) -> dict[UUID, Report]:
    async with system_context(session):
        rows = await session.scalars(select(Report).where(Report.inspection_id.in_(inspection_ids)))
        return {r.inspection_id: r for r in rows.all()}


async def report_by_code(session: AsyncSession, code: str) -> tuple[Report, Inspection]:
    async with system_context(session):
        report = await session.scalar(select(Report).where(Report.public_code == code.upper()))
        if report is None:
            raise NotFound("cheki.not_found")
        job = await session.get(Inspection, report.inspection_id)
    assert job is not None
    return report, job


async def listing_report(
    session: AsyncSession, listing_id: UUID, *, current_fingerprint: str, now: datetime
) -> tuple[Report, Inspection] | None:
    """The newest report that still describes the listing as it is."""
    query = (
        select(Report, Inspection)
        .join(Inspection, Inspection.id == Report.inspection_id)
        .outerjoin(Complaint, Complaint.inspection_id == Inspection.id)
        .where(
            Inspection.listing_id == listing_id,
            Inspection.subject_fingerprint == current_fingerprint,
            Report.created_at > now - REPORT_VALID_FOR,
            or_(Complaint.id.is_(None), Complaint.status != "upheld"),
        )
        .order_by(Report.created_at.desc())
        .limit(1)
    )
    async with system_context(session):
        row = (await session.execute(query)).first()
    return (row[0], row[1]) if row else None


async def photo_ids_of_requester(session: AsyncSession, user_id: UUID) -> list[UUID]:
    """Report photos of this person's devices, for erasure. Requires the system context."""
    rows = await session.execute(
        select(Report.photo_media_ids)
        .join(Inspection, Inspection.id == Report.inspection_id)
        .where(Inspection.requester_user_id == user_id)
    )
    return [i for (ids,) in rows.all() for i in ids]


# --- complaints and audits ----------------------------------------------------------------------


async def complaints_of(session: AsyncSession, inspection_ids: list[UUID]) -> dict[UUID, Complaint]:
    async with system_context(session):
        rows = await session.scalars(
            select(Complaint).where(Complaint.inspection_id.in_(inspection_ids))
        )
        return {r.inspection_id: r for r in rows.all()}


async def complain(
    session: AsyncSession,
    user_id: UUID,
    inspection_id: UUID,
    *,
    reason: str,
    detail: str,
    now: datetime,
) -> Complaint:
    async with system_context(session):
        job = await _job(session, inspection_id)
        if job.requester_user_id != user_id:
            raise NotFound("cheki.not_found")
        if job.inspector_id is None or job.status not in ("accepted", "completed"):
            raise Conflict("cheki.wrong_state")
        if job.completed_at and now > job.completed_at + COMPLAIN_WITHIN:
            raise Conflict("cheki.complaint_late")
        if await session.scalar(select(Complaint.id).where(Complaint.inspection_id == job.id)):
            raise Conflict("cheki.already_complained")
        row = Complaint(inspection_id=job.id, reason=reason, detail=detail, status="open")
        session.add(row)
        await session.flush()
        await session.refresh(row)
    return row


async def open_complaints(session: AsyncSession) -> list[tuple[Complaint, Inspection]]:
    async with system_context(session):
        rows = await session.execute(
            select(Complaint, Inspection)
            .join(Inspection, Inspection.id == Complaint.inspection_id)
            .where(Complaint.status == "open")
            .order_by(Complaint.id)
            .limit(100)
        )
        return [(c, i) for c, i in rows.all()]


async def decide_complaint(
    session: AsyncSession,
    complaint_id: UUID,
    *,
    upheld: bool,
    note: str,
    staff_id: UUID,
    now: datetime,
) -> tuple[Complaint, Inspection]:
    """Upheld: the report stops counting and the fee split is reversed in the books. The money
    between customer and inspector is settled by them."""
    async with system_context(session):
        row = await session.get(Complaint, complaint_id, with_for_update=True)
        if row is None:
            raise NotFound("cheki.not_found")
        if row.status != "open":
            raise Conflict("cheki.wrong_state")
        job = await _job(session, row.inspection_id)
        inspector = (
            await session.get(Inspector, job.inspector_id, with_for_update=True)
            if job.inspector_id
            else None
        )
        if staff_id in (job.requester_user_id, inspector.user_id if inspector else None):
            raise Forbidden("cheki.own_application")
        row.status = "upheld" if upheld else "rejected"
        row.decision_note, row.decided_by_user_id, row.decided_at = note, staff_id, now
        row.updated_at = now
        await session.flush()
        if upheld and inspector:
            if job.status == "completed":
                await _book_split(session, job, inspector.id, reverse=True, now=now)
            else:
                job.status, job.updated_at = "cancelled", now
            await _strike(session, inspector, now=now)
        await session.flush()
    return row, job


async def _strike(session: AsyncSession, inspector: Inspector, *, now: datetime) -> None:
    since = now - STRIKE_WINDOW
    upheld = await session.scalar(
        select(func.count())
        .select_from(Complaint)
        .join(Inspection, Inspection.id == Complaint.inspection_id)
        .where(
            Inspection.inspector_id == inspector.id,
            Complaint.status == "upheld",
            Complaint.decided_at >= since,
        )
    )
    failed = await session.scalar(
        select(func.count())
        .select_from(Audit)
        .where(
            Audit.inspector_id == inspector.id,
            Audit.verdict == "failed",
            Audit.created_at >= since,
        )
    )
    if inspector.status == "approved" and max(upheld or 0, failed or 0) >= STRIKES:
        inspector.status, inspector.status_note = "suspended", "auto: repeated findings"
        inspector.updated_at = now
        await _release_all(session, inspector.id, now=now)


async def audit_queue(session: AsyncSession, *, limit: int = 20) -> list[Inspection]:
    """Completed jobs nobody has audited, in an order an inspector cannot predict."""
    query = (
        select(Inspection)
        .outerjoin(Audit, Audit.inspection_id == Inspection.id)
        .where(Inspection.status == "completed", Audit.id.is_(None))
        .order_by(func.random())
        .limit(limit)
    )
    async with system_context(session):
        return list((await session.scalars(query)).all())


async def audit(
    session: AsyncSession,
    inspection_id: UUID,
    *,
    verdict: str,
    note: str,
    staff_id: UUID,
    now: datetime,
) -> Audit:
    async with system_context(session):
        job = await _job(session, inspection_id)
        if job.status != "completed" or job.inspector_id is None:
            raise Conflict("cheki.wrong_state")
        inspector = await session.get(Inspector, job.inspector_id, with_for_update=True)
        assert inspector is not None
        if staff_id in (job.requester_user_id, inspector.user_id):
            raise Forbidden("cheki.own_application")
        if await session.scalar(select(Audit.id).where(Audit.inspection_id == job.id)):
            raise Conflict("cheki.already_audited")
        row = Audit(
            inspector_id=inspector.id,
            inspection_id=job.id,
            verdict=verdict,
            note=note,
            auditor_user_id=staff_id,
            created_at=now,
        )
        session.add(row)
        await session.flush()
        if verdict == "failed":
            await _strike(session, inspector, now=now)
        await session.flush()
    return row


async def record_of(session: AsyncSession, inspector_id: UUID) -> dict[str, int]:
    """An inspector's track record, shown with their reports."""
    async with system_context(session):
        done = await session.scalar(
            select(func.count()).select_from(Report).where(Report.inspector_id == inspector_id)
        )
        rows = await session.execute(
            select(Audit.verdict, func.count())
            .where(Audit.inspector_id == inspector_id)
            .group_by(Audit.verdict)
        )
        audits = dict(rows.all())
    return {
        "reports": done or 0,
        "audits_passed": audits.get("passed", 0),
        "audits_failed": audits.get("failed", 0),
    }


async def numbers(session: AsyncSession, *, now: datetime) -> dict[str, int]:
    """Stage 7: "inspector audits passed"."""

    async def count(model: Any, *where: Any) -> int:
        return await session.scalar(select(func.count()).select_from(model).where(*where)) or 0

    async with system_context(session):
        return {
            "certified_inspectors": await count(
                Inspector, Inspector.status == "approved", Inspector.certified_until > now
            ),
            "waiting_applications": await count(Inspector, Inspector.status == "applied"),
            "reports": await count(Report),
            "audits_passed": await count(Audit, Audit.verdict == "passed"),
            "audits_failed": await count(Audit, Audit.verdict == "failed"),
            "open_complaints": await count(Complaint, Complaint.status == "open"),
            "open_jobs": await count(Inspection, Inspection.status == "requested"),
        }


# --- the hourly sweep ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Due:
    job: Inspection
    outcome: str  # 'expired' | 'released'
    inspector_id: UUID | None


async def sweep(session: AsyncSession, *, now: datetime) -> list[Due]:
    """Requires the system context."""
    out: list[Due] = []
    rows = await session.scalars(
        select(Inspection)
        .where(
            or_(
                (Inspection.status == "requested") & (Inspection.expires_at <= now),
                (Inspection.status == "accepted") & (Inspection.accepted_at <= now - DO_WITHIN),
            )
        )
        .with_for_update(skip_locked=True)
        .limit(500)
    )
    for job in rows.all():
        if job.status == "requested":
            job.status, job.updated_at = "expired", now
            out.append(Due(job, "expired", None))
        else:
            inspector_id = job.inspector_id
            _release(job, now)
            out.append(Due(job, "released", inspector_id))
    await session.flush()
    return out


async def expiring_certificates(session: AsyncSession, *, now: datetime) -> list[Inspector]:
    async with system_context(session):
        rows = await session.scalars(
            select(Inspector).where(
                Inspector.status == "approved",
                Inspector.certified_until > now,
                Inspector.certified_until <= now + timedelta(days=30),
            )
        )
        return list(rows.all())
