"""Reviews and reports facade (S6-05).

Gate (PRD §5.3): the customer confirmed collection themselves, the ticket has evidence, and the
window is open — all decided by `tickets.service.review_gate`. A shop can reply once and never
delete; moderators hide (the row stays for appeals); reports are visible only to the reporter and
staff, so a shop never learns who reported it.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.businesses import service as businesses
from app.modules.reviews import repo
from app.modules.reviews.models import (
    HIDE_REASONS,
    REPORT_REASONS,
    Report,
    Review,
)
from app.modules.tickets import service as tickets

CREATED = "review.created"
REPLIED = "review.replied"
HIDDEN = "review.hidden"


async def create(
    session: AsyncSession,
    *,
    customer_ref: str,
    ticket_id: UUID,
    rating: int,
    body: str | None,
    lang: str,
    now: datetime,
) -> Review:
    existing = await repo.by_ticket(session, ticket_id)
    if existing is not None:
        if existing.customer_ref != customer_ref:
            raise NotFound("ticket.not_found")
        raise Conflict("review.already_exists")
    ticket = await tickets.review_gate(
        session, customer_ref=customer_ref, ticket_id=ticket_id, now=now
    )
    review = Review(
        id=uuid7(),
        ticket_id=ticket.id,
        business_id=ticket.business_id,
        customer_ref=customer_ref,
        rating=rating,
        body=(body or "").strip() or None,
        lang=lang,
    )
    session.add(review)
    try:
        await session.flush()
    except IntegrityError as exc:  # two taps at once: the unique index decides
        raise Conflict("review.already_exists") from exc
    await enqueue(session, CREATED, {"review_id": str(review.id)})
    return review


async def mine_for(
    session: AsyncSession, customer_ref: str, ticket_ids: list[UUID]
) -> dict[UUID, Review]:
    return {
        t: r
        for t, r in (await repo.by_tickets(session, ticket_ids)).items()
        if r.customer_ref == customer_ref
    }


async def for_ticket(session: AsyncSession, ticket_id: UUID) -> Review | None:
    return await repo.by_ticket(session, ticket_id)


async def public_page(
    session: AsyncSession, business_id: UUID, *, before: UUID | None, limit: int
) -> list[Review]:
    return await repo.page(
        session, business_id=business_id, published_only=True, before=before, limit=limit
    )


async def shop_page(
    session: AsyncSession, business_id: UUID, *, before: UUID | None, limit: int
) -> list[Review]:
    return await repo.page(
        session, business_id=business_id, published_only=False, before=before, limit=limit
    )


async def summaries(
    session: AsyncSession, business_ids: list[UUID]
) -> dict[UUID, tuple[int, float, dict[int, int]]]:
    return await repo.summaries(session, business_ids)


async def unanswered(session: AsyncSession, business_id: UUID) -> int:
    return await repo.unanswered(session, business_id)


async def reply(
    session: AsyncSession,
    *,
    business_id: UUID,
    review_id: UUID,
    user_id: UUID,
    text: str,
    now: datetime,
) -> Review:
    review = await repo.get(session, review_id, lock=True)
    if review is None or review.business_id != business_id:
        raise NotFound("review.not_found")
    if review.status != "published":
        raise Conflict("review.hidden")
    if review.reply_text is not None:
        raise Conflict("review.already_replied")
    review.reply_text = text.strip()
    review.replied_at = now
    review.replied_by_user_id = user_id
    review.updated_at = now
    await session.flush()
    await enqueue(session, REPLIED, {"review_id": str(review.id)})
    return review


async def hide(
    session: AsyncSession, *, review_id: UUID, staff_user_id: UUID, reason: str, now: datetime
) -> Review:
    """Moderator action (caller holds `business.moderate`)."""
    if reason not in HIDE_REASONS:
        raise AppError("review.invalid_reason", status=422, title="Unknown reason")
    review = await repo.get(session, review_id, lock=True)
    if review is None:
        raise NotFound("review.not_found")
    if review.status != "hidden":
        review.status = "hidden"
        review.hidden_reason = reason
        review.hidden_at = now
        review.hidden_by_user_id = staff_user_id
        review.updated_at = now
        await session.flush()
        await enqueue(session, HIDDEN, {"review_id": str(review.id)})
    return review


async def restore(session: AsyncSession, *, review_id: UUID, now: datetime) -> Review:
    review = await repo.get(session, review_id, lock=True)
    if review is None:
        raise NotFound("review.not_found")
    if review.status == "hidden":
        review.status = "published"
        review.hidden_reason = None
        review.hidden_at = None
        review.hidden_by_user_id = None
        review.updated_at = now
        await session.flush()
    return review


# --- reports -----------------------------------------------------------------------------------


async def report(
    session: AsyncSession,
    *,
    reporter_user_id: UUID,
    subject_type: str,
    subject_id: UUID,
    reason: str,
    note: str | None,
) -> Report:
    if subject_type not in ("review", "business") or reason not in REPORT_REASONS:
        raise AppError("report.invalid", status=422, title="Unknown subject or reason")
    if subject_type == "review":
        review = await repo.get(session, subject_id)
        if review is None or review.status != "published":
            raise NotFound("review.not_found")
        subject_business_id = review.business_id
    else:
        business = await businesses.get_business(session, subject_id)
        if business is None or business.status != "active":
            raise NotFound("business.not_found")
        subject_business_id = business.id
    if await repo.report_exists(session, reporter_user_id, subject_type, subject_id):
        raise Conflict("report.already_sent")
    row = Report(
        id=uuid7(),
        subject_type=subject_type,
        subject_id=subject_id,
        subject_business_id=subject_business_id,
        reporter_user_id=reporter_user_id,
        reason=reason,
        note=(note or "").strip() or None,
    )
    session.add(row)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise Conflict("report.already_sent") from exc
    return row


async def report_message(
    session: AsyncSession,
    *,
    message_id: UUID,
    business_id: UUID,
    reporter_user_id: UUID | None,
    reporter_ref: str | None,
    reason: str,
    note: str | None,
) -> Report:
    """A chat message. The caller has proven the reporter is the other side of that thread."""
    if reason not in REPORT_REASONS:
        raise AppError("report.invalid", status=422, title="Unknown reason")
    row = Report(
        id=uuid7(),
        subject_type="message",
        subject_id=message_id,
        subject_business_id=business_id,
        reporter_user_id=reporter_user_id,
        reporter_ref=reporter_ref,
        reason=reason,
        note=(note or "").strip() or None,
    )
    session.add(row)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise Conflict("report.already_sent") from exc
    return row


async def get_report(session: AsyncSession, report_id: UUID) -> Report:
    row = await repo.get_report(session, report_id)
    if row is None:
        raise NotFound("report.not_found")
    return row


async def open_message_reports(session: AsyncSession, message_ids: list[UUID]) -> set[UUID]:
    return await repo.open_subjects(session, "message", message_ids)


PUBLIC_SUBJECTS = ("review", "business")
MESSAGE_SUBJECTS = ("message",)


async def report_queue(
    session: AsyncSession,
    *,
    status: str | None,
    before: UUID | None,
    limit: int,
    subjects: tuple[str, ...] = PUBLIC_SUBJECTS,
) -> list[Report]:
    return await repo.report_page(
        session, subjects=subjects, status=status, before=before, limit=limit
    )


async def resolve_report(
    session: AsyncSession,
    *,
    report_id: UUID,
    staff_user_id: UUID,
    action: str,
    hide_reason: str | None,
    now: datetime,
) -> Report:
    """`action`: `dismiss`, `hide_review`, or `hide_message` (the caller hides the message itself:
    it belongs to the conversations module)."""
    row = await repo.get_report(session, report_id, lock=True)
    if row is None:
        raise NotFound("report.not_found")
    if row.status != "open":
        raise Conflict("report.already_handled")
    if action == "hide_review":
        if row.subject_type != "review":
            raise AppError("report.not_a_review", status=422, title="This report is about a shop")
        candidate = hide_reason or row.reason
        await hide(
            session,
            review_id=row.subject_id,
            staff_user_id=staff_user_id,
            reason=candidate if candidate in HIDE_REASONS else "other",
            now=now,
        )
        row.status, row.outcome = "actioned", "review_hidden"
    elif action == "hide_message":
        if row.subject_type != "message":
            raise AppError("report.not_a_message", status=422, title="Not a message report")
        row.status, row.outcome = "actioned", "message_hidden"
    elif action == "dismiss":
        row.status, row.outcome = "dismissed", "no_action"
    else:
        raise AppError("report.invalid_action", status=422, title="Unknown action")
    row.handled_by_user_id = staff_user_id
    row.handled_at = now
    row.updated_at = now
    await session.flush()
    return row


async def open_reports(session: AsyncSession, subjects: tuple[str, ...] = PUBLIC_SUBJECTS) -> int:
    return await repo.open_report_count(session, subjects)


async def platform_stats(session: AsyncSession, since: datetime) -> dict[str, object]:
    return await repo.platform_stats(session, since)


async def load_for_worker(session: AsyncSession, review_id: UUID) -> Review | None:
    async with system_context(session):
        return await repo.get(session, review_id)


async def claim_guest_reviews(session: AsyncSession, *, guest_ref: str, user_ref: str) -> None:
    """After sign-in: reviews of the guest identity of this phone become the account's."""
    async with system_context(session):
        await session.execute(
            update(Review).where(Review.customer_ref == guest_ref).values(customer_ref=user_ref)
        )
