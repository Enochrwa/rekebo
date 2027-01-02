"""Community rules (Sprint 31, ADR-0048).

Reads and writes run in the system context; who may do what is decided by the composition layer
(`api/v1/community.py`), which passes the acting person or shop in."""

import hashlib
import hmac
import json
import re
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Conflict, NotFound, TooManyRequests
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.community.models import (
    Block,
    CommunityReport,
    Mark,
    Question,
    RepairStory,
    ViewCount,
    ViewSeen,
)

__all__ = [
    "ACK_WINDOW",
    "CONSENT_VERSION",
    "Block",
    "CommunityReport",
    "Question",
    "RepairStory",
    "answer",
    "ask",
    "block",
    "blocks",
    "check_consent",
    "consent_words",
    "content_hash",
    "count_view",
    "create_story",
    "delete_unanswered",
    "end_story",
    "helpful_counts",
    "hidden_targets",
    "moderate",
    "my_marks",
    "open_reports",
    "publish",
    "published_stories",
    "question",
    "questions_on",
    "remove_question",
    "report",
    "require_no_personal_data",
    "saved",
    "set_mark",
    "stories_of",
    "story",
    "sweep",
    "threads",
    "ticket_ids_with_story",
    "unblock",
    "view_counts",
]

Cursor = tuple[datetime, UUID]
PHOTO_PURPOSE = "story_photo"
QUESTIONS_PER_DAY = 10
REPORTS_PER_DAY = 20
ACK_WINDOW = timedelta(hours=24)

# --- consent wording --------------------------------------------------------------------------

CONSENT_VERSION = "2027-01-03"
CONSENT_WORDS = {
    "en": (
        "I agree that this shop may publish these two photos and this text on Rekebo, where "
        "anyone can see and share them. My name, phone number and device numbers are not shown. "
        "I can withdraw at any time, and Rekebo then takes the story and its photos down. "
        "Copies that people already saved cannot be recalled."
    ),
    "fr": (
        "J'accepte que cette boutique publie ces deux photos et ce texte sur Rekebo, où chacun "
        "peut les voir et les partager. Mon nom, mon numéro et les numéros de l'appareil ne sont "
        "pas affichés. Je peux retirer mon accord à tout moment : Rekebo retire alors l'histoire "
        "et ses photos. Les copies déjà enregistrées par d'autres ne peuvent pas être rappelées."
    ),
}


def consent_words(lang: str) -> tuple[str, str]:
    """The language actually shown and its text. Kinyarwanda falls back to English until a
    native writer supplies it (H-40): a consent text must never be a placeholder."""
    used = lang if lang in CONSENT_WORDS else "en"
    return used, CONSENT_WORDS[used]


def content_hash(story: RepairStory) -> str:
    """What the customer was shown. Consent names this, so it cannot be moved to other words."""
    shown = [story.title, story.body, str(story.before_media_id), str(story.after_media_id)]
    return hashlib.sha256(json.dumps(shown, ensure_ascii=False).encode()).hexdigest()


# --- text rules -------------------------------------------------------------------------------

_LONG_NUMBER = re.compile(r"(?:\d[\s().\-]{0,2}){8,}\d")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.\w{2,}")


def require_no_personal_data(*texts: str) -> None:
    """Public text must not carry phone numbers, IMEIs, ID numbers or e-mail addresses."""
    if any(_LONG_NUMBER.search(t) or _EMAIL.search(t) for t in texts):
        raise AppError(
            "community.personal_data", status=422, title="Remove phone numbers and e-mails"
        )


# --- stories ----------------------------------------------------------------------------------


async def create_story(
    session: AsyncSession,
    *,
    business_id: UUID,
    ticket_id: UUID,
    customer_ref: str,
    author_user_id: UUID,
    category_id: UUID,
    title: str,
    body: str,
    lang: str,
    before_media_id: UUID,
    after_media_id: UUID,
    now: datetime,
) -> RepairStory:
    require_no_personal_data(title, body)
    async with system_context(session):
        taken = await session.scalar(
            select(RepairStory.id).where(RepairStory.ticket_id == ticket_id)
        )
        if taken:
            raise Conflict("community.story_exists")
        row = RepairStory(
            id=uuid7(),
            business_id=business_id,
            ticket_id=ticket_id,
            customer_ref=customer_ref,
            author_user_id=author_user_id,
            category_id=category_id,
            title=title,
            body=body,
            lang=lang,
            before_media_id=before_media_id,
            after_media_id=after_media_id,
            created_at=now,
        )
        session.add(row)
        await session.flush()
    return row


async def story(session: AsyncSession, story_id: UUID, *, lock: bool = False) -> RepairStory:
    async with system_context(session):
        stmt = select(RepairStory).where(RepairStory.id == story_id)
        row = await session.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise NotFound("community.story_not_found")
    return row


async def published_stories(
    session: AsyncSession,
    *,
    business_id: UUID | None = None,
    category_id: UUID | None = None,
    cursor: Cursor | None = None,
    limit: int = 12,
) -> list[RepairStory]:
    stmt = select(RepairStory).where(RepairStory.status == "published")
    if business_id:
        stmt = stmt.where(RepairStory.business_id == business_id)
    if category_id:
        stmt = stmt.where(RepairStory.category_id == category_id)
    if cursor:
        stmt = stmt.where(tuple_(RepairStory.published_at, RepairStory.id) < cursor)
    stmt = stmt.order_by(RepairStory.published_at.desc(), RepairStory.id.desc()).limit(limit)
    async with system_context(session):
        return list((await session.scalars(stmt)).all())


async def story_category_ids(session: AsyncSession, *, limit: int = 12) -> list[UUID]:
    """Categories that have published stories, the fullest first."""
    stmt = (
        select(RepairStory.category_id)
        .where(RepairStory.status == "published")
        .group_by(RepairStory.category_id)
        .order_by(func.count().desc(), RepairStory.category_id)
        .limit(limit)
    )
    async with system_context(session):
        return list((await session.scalars(stmt)).all())


async def shop_summary(session: AsyncSession, business_id: UUID) -> dict[str, int]:
    """What waits for the shop, and how its published stories are doing. Counts only."""
    published = select(RepairStory.id).where(
        RepairStory.business_id == business_id, RepairStory.status == "published"
    )
    queries = {
        "unanswered": select(func.count())
        .select_from(Question)
        .where(
            Question.business_id == business_id,
            Question.status == "published",
            Question.answer_body.is_(None),
        ),
        "awaiting_consent": select(func.count())
        .select_from(RepairStory)
        .where(RepairStory.business_id == business_id, RepairStory.status == "awaiting_consent"),
        "published_stories": select(func.count()).select_from(published.subquery()),
        "story_views": select(func.coalesce(func.sum(ViewCount.views), 0)).where(
            ViewCount.subject_kind == "story", ViewCount.subject_id.in_(published)
        ),
        "helpful": select(func.count())
        .select_from(Mark)
        .where(
            Mark.subject_kind == "story", Mark.kind == "helpful", Mark.subject_id.in_(published)
        ),
    }
    async with system_context(session):
        return {name: int(await session.scalar(q) or 0) for name, q in queries.items()}


async def stories_of(
    session: AsyncSession, *, business_id: UUID | None = None, customer_ref: str | None = None
) -> list[RepairStory]:
    if (business_id is None) == (customer_ref is None):
        raise ValueError("one of business_id or customer_ref")
    stmt = select(RepairStory).where(RepairStory.status != "removed")
    stmt = stmt.where(
        RepairStory.business_id == business_id
        if business_id
        else RepairStory.customer_ref == customer_ref
    )
    stmt = stmt.order_by(RepairStory.created_at.desc()).limit(100)
    async with system_context(session):
        return list((await session.scalars(stmt)).all())


async def ticket_ids_with_story(session: AsyncSession, business_id: UUID) -> set[UUID]:
    async with system_context(session):
        stmt = select(RepairStory.ticket_id).where(RepairStory.business_id == business_id)
        return set((await session.scalars(stmt)).all())


def check_consent(row: RepairStory, *, version: str, shown_hash: str) -> None:
    if row.status != "awaiting_consent":
        raise Conflict("community.story_not_waiting")
    if version != CONSENT_VERSION or not hmac.compare_digest(shown_hash, content_hash(row)):
        raise Conflict("community.consent_outdated")


async def publish(
    session: AsyncSession,
    row: RepairStory,
    *,
    before_photo_id: UUID,
    after_photo_id: UUID,
    lang: str,
    ip_hash: str | None,
    now: datetime,
) -> None:
    async with system_context(session):
        row.before_photo_id, row.after_photo_id = before_photo_id, after_photo_id
        row.status = "published"
        row.consent_version = CONSENT_VERSION
        row.consent_lang = consent_words(lang)[0]
        row.consent_hash = content_hash(row)
        row.consent_ip_hash = ip_hash
        row.consented_at = row.published_at = now
        await session.flush()


async def end_story(
    session: AsyncSession, row: RepairStory, status: str, *, now: datetime
) -> list[UUID]:
    """Take a story out of public view. Returns the public photos for the caller to delete."""
    photos = [p for p in (row.before_photo_id, row.after_photo_id) if p]
    async with system_context(session):
        row.status, row.ended_at = status, now
        row.before_photo_id = row.after_photo_id = None
        await session.flush()
    return photos


async def delete_unanswered(session: AsyncSession, row: RepairStory) -> None:
    """A request the customer never answered leaves no trace."""
    async with system_context(session):
        await session.execute(delete(RepairStory).where(RepairStory.id == row.id))


# --- questions --------------------------------------------------------------------------------


async def ask(
    session: AsyncSession,
    *,
    subject_kind: str,
    subject_id: UUID,
    business_id: UUID,
    user_id: UUID,
    body: str,
    now: datetime,
) -> Question:
    require_no_personal_data(body)
    async with system_context(session):
        blocked = await session.scalar(
            select(Block.id).where(
                Block.business_id == business_id, Block.blocked_user_id == user_id
            )
        )
        if blocked:
            raise Conflict("community.cannot_ask")
        today = await session.scalar(
            select(func.count())
            .select_from(Question)
            .where(Question.author_user_id == user_id, Question.created_at > now - timedelta(1))
        )
        if (today or 0) >= QUESTIONS_PER_DAY:
            raise TooManyRequests("community.daily_limit", retry_after=3600)
        row = Question(
            id=uuid7(),
            subject_kind=subject_kind,
            subject_id=subject_id,
            business_id=business_id,
            author_user_id=user_id,
            body=body,
            created_at=now,
        )
        session.add(row)
        await session.flush()
    return row


async def questions_on(
    session: AsyncSession, *, subject_kind: str, subject_id: UUID, viewer_id: UUID | None
) -> list[Question]:
    stmt = select(Question).where(
        Question.subject_kind == subject_kind,
        Question.subject_id == subject_id,
        Question.status == "published",
    )
    if viewer_id:
        hidden = select(Block.blocked_user_id).where(Block.user_id == viewer_id)
        stmt = stmt.where(Question.author_user_id.not_in(hidden))
    stmt = stmt.order_by(Question.created_at.desc()).limit(50)
    async with system_context(session):
        return list((await session.scalars(stmt)).all())


async def question(session: AsyncSession, question_id: UUID) -> Question:
    async with system_context(session):
        row = await session.get(Question, question_id)
    if row is None or row.status == "removed":
        raise NotFound("community.question_not_found")
    return row


async def threads(
    session: AsyncSession,
    *,
    business_id: UUID | None = None,
    user_id: UUID | None = None,
    cursor: Cursor | None = None,
    limit: int = 20,
) -> list[Question]:
    if (business_id is None) == (user_id is None):
        raise ValueError("one of business_id or user_id")
    stmt = select(Question).where(Question.status != "removed")
    stmt = stmt.where(
        Question.business_id == business_id if business_id else Question.author_user_id == user_id
    )
    if business_id:
        stmt = stmt.where(Question.status == "published")
    if cursor:
        stmt = stmt.where(tuple_(Question.created_at, Question.id) < cursor)
    stmt = stmt.order_by(Question.created_at.desc(), Question.id.desc()).limit(limit)
    async with system_context(session):
        return list((await session.scalars(stmt)).all())


async def answer(
    session: AsyncSession,
    *,
    business_id: UUID,
    question_id: UUID,
    user_id: UUID,
    body: str,
    now: datetime,
) -> tuple[Question, bool]:
    """Returns the question and whether this is its first answer."""
    require_no_personal_data(body)
    row = await question(session, question_id)
    if row.business_id != business_id or row.status != "published":
        raise NotFound("community.question_not_found")
    if row.answer_hidden:
        raise Conflict("community.answer_hidden")
    first = row.answer_body is None
    async with system_context(session):
        row.answer_body, row.answered_by_user_id, row.answered_at = body, user_id, now
        await session.flush()
    return row, first


async def remove_question(
    session: AsyncSession, *, user_id: UUID, question_id: UUID, now: datetime
) -> None:
    row = await question(session, question_id)
    if row.author_user_id != user_id:
        raise NotFound("community.question_not_found")
    async with system_context(session):
        row.status, row.ended_at = "removed", now
        await session.flush()


# --- marks and views --------------------------------------------------------------------------


async def set_mark(
    session: AsyncSession,
    *,
    user_id: UUID,
    subject_kind: str,
    subject_id: UUID,
    kind: str,
    on: bool,
) -> None:
    async with system_context(session):
        if on:
            await session.execute(
                insert(Mark)
                .values(
                    id=uuid7(),
                    user_id=user_id,
                    subject_kind=subject_kind,
                    subject_id=subject_id,
                    kind=kind,
                )
                .on_conflict_do_nothing()
            )
        else:
            await session.execute(
                delete(Mark).where(
                    Mark.user_id == user_id,
                    Mark.subject_kind == subject_kind,
                    Mark.subject_id == subject_id,
                    Mark.kind == kind,
                )
            )


async def my_marks(
    session: AsyncSession, *, user_id: UUID, subject_kind: str, subject_id: UUID
) -> set[str]:
    stmt = select(Mark.kind).where(
        Mark.user_id == user_id,
        Mark.subject_kind == subject_kind,
        Mark.subject_id == subject_id,
    )
    async with system_context(session):
        return set((await session.scalars(stmt)).all())


async def saved(session: AsyncSession, user_id: UUID) -> list[tuple[str, UUID]]:
    stmt = (
        select(Mark.subject_kind, Mark.subject_id)
        .where(Mark.user_id == user_id, Mark.kind == "saved")
        .order_by(Mark.created_at.desc())
        .limit(100)
    )
    async with system_context(session):
        return [(k, i) for k, i in (await session.execute(stmt)).all()]


async def helpful_counts(
    session: AsyncSession, subject_kind: str, ids: Iterable[UUID]
) -> dict[UUID, int]:
    stmt = (
        select(Mark.subject_id, func.count())
        .where(
            Mark.subject_kind == subject_kind,
            Mark.subject_id.in_(list(ids)),
            Mark.kind == "helpful",
        )
        .group_by(Mark.subject_id)
    )
    async with system_context(session):
        return {i: n for i, n in (await session.execute(stmt)).all()}


async def count_view(
    session: AsyncSession, *, subject_kind: str, subject_id: UUID, visitor: str, now: datetime
) -> None:
    """One count per visitor per item per day. The visitor value is a daily hash, not an address."""
    day = now.date()
    digest = hashlib.sha256(f"{day.isoformat()}:{visitor}".encode()).hexdigest()
    async with system_context(session):
        fresh = await session.scalar(
            insert(ViewSeen)
            .values(
                id=uuid7(),
                subject_kind=subject_kind,
                subject_id=subject_id,
                day=day,
                visitor=digest,
            )
            .on_conflict_do_nothing()
            .returning(ViewSeen.id)
        )
        if fresh is None:
            return
        await session.execute(
            insert(ViewCount)
            .values(id=uuid7(), subject_kind=subject_kind, subject_id=subject_id, views=1)
            .on_conflict_do_update(
                index_elements=["subject_kind", "subject_id"],
                set_={"views": ViewCount.views + 1},
            )
        )


async def view_counts(
    session: AsyncSession, subject_kind: str, ids: Iterable[UUID]
) -> dict[UUID, int]:
    stmt = select(ViewCount.subject_id, ViewCount.views).where(
        ViewCount.subject_kind == subject_kind, ViewCount.subject_id.in_(list(ids))
    )
    async with system_context(session):
        return {i: n for i, n in (await session.execute(stmt)).all()}


# --- blocks -----------------------------------------------------------------------------------


async def block(
    session: AsyncSession,
    *,
    question_id: UUID,
    user_id: UUID | None = None,
    business_id: UUID | None = None,
) -> None:
    """Blocks whoever wrote the question, without ever telling the blocker who that is."""
    row = await question(session, question_id)
    if business_id and row.business_id != business_id:
        raise NotFound("community.question_not_found")
    if user_id == row.author_user_id:
        raise Conflict("community.cannot_block_self")
    async with system_context(session):
        await session.execute(
            insert(Block)
            .values(
                id=uuid7(),
                user_id=user_id,
                business_id=business_id,
                blocked_user_id=row.author_user_id,
                note=row.body[:80],
            )
            .on_conflict_do_nothing()
        )


async def blocks(
    session: AsyncSession, *, user_id: UUID | None = None, business_id: UUID | None = None
) -> list[Block]:
    if (business_id is None) == (user_id is None):
        raise ValueError("one of business_id or user_id")
    stmt = select(Block).where(
        Block.business_id == business_id if business_id else Block.user_id == user_id
    )
    async with system_context(session):
        return list((await session.scalars(stmt.order_by(Block.created_at.desc()))).all())


async def unblock(
    session: AsyncSession,
    *,
    block_id: UUID,
    user_id: UUID | None = None,
    business_id: UUID | None = None,
) -> None:
    if (business_id is None) == (user_id is None):
        raise ValueError("one of business_id or user_id")
    mine = Block.business_id == business_id if business_id else Block.user_id == user_id
    async with system_context(session):
        await session.execute(delete(Block).where(Block.id == block_id, mine))


# --- reports and moderation -------------------------------------------------------------------


async def report(
    session: AsyncSession,
    *,
    target_kind: str,
    target_id: UUID,
    reason: str,
    user_id: UUID,
    now: datetime,
) -> CommunityReport:
    """Acknowledged as it is filed (S31-02 asks for 24 hours). One per person per target."""
    if target_kind == "story":
        if (await story(session, target_id)).status != "published":
            raise NotFound("community.story_not_found")
    else:
        row = await question(session, target_id)
        if row.status != "published" or (target_kind == "answer" and row.answer_body is None):
            raise NotFound("community.question_not_found")
    async with system_context(session):
        existing = await session.scalar(
            select(CommunityReport).where(
                CommunityReport.target_kind == target_kind,
                CommunityReport.target_id == target_id,
                CommunityReport.reporter_user_id == user_id,
            )
        )
        if existing:
            return existing
        today = await session.scalar(
            select(func.count())
            .select_from(CommunityReport)
            .where(
                CommunityReport.reporter_user_id == user_id,
                CommunityReport.created_at > now - timedelta(1),
            )
        )
        if (today or 0) >= REPORTS_PER_DAY:
            raise TooManyRequests("community.daily_limit", retry_after=3600)
        filed = CommunityReport(
            id=uuid7(),
            target_kind=target_kind,
            target_id=target_id,
            reporter_user_id=user_id,
            reason=reason,
            acknowledged_at=now,
            created_at=now,
        )
        session.add(filed)
        await session.flush()
    return filed


async def open_reports(session: AsyncSession) -> list[CommunityReport]:
    stmt = (
        select(CommunityReport)
        .where(CommunityReport.resolved_at.is_(None))
        .order_by(CommunityReport.created_at)
        .limit(200)
    )
    async with system_context(session):
        return list((await session.scalars(stmt)).all())


async def hidden_targets(session: AsyncSession) -> list[tuple[str, UUID, str, datetime]]:
    """Hidden items, so staff can restore one."""
    async with system_context(session):
        stories = (
            await session.scalars(
                select(RepairStory).where(RepairStory.status == "hidden").limit(50)
            )
        ).all()
        rows = (
            await session.scalars(
                select(Question)
                .where(or_(Question.status == "hidden", Question.answer_hidden.is_(True)))
                .limit(50)
            )
        ).all()
    out = [("story", s.id, s.title, s.ended_at or s.created_at) for s in stories]
    for q in rows:
        if q.status == "hidden":
            out.append(("question", q.id, q.body, q.ended_at or q.created_at))
        if q.answer_hidden:
            out.append(("answer", q.id, q.answer_body or "", q.answered_at or q.created_at))
    return out


async def moderate(
    session: AsyncSession,
    *,
    target_kind: str,
    target_id: UUID,
    action: str,
    reason: str,
    now: datetime,
) -> list[UUID]:
    """Returns the people whose reports this closed. A hidden story keeps its public photos
    until retention removes them, so that a mistake can be undone."""
    if action == "hide" and not reason.strip():
        raise AppError("community.reason_required", status=422, title="Say why")
    async with system_context(session):
        if target_kind == "story":
            item = await story(session, target_id, lock=True)
            if action == "hide" and item.status == "published":
                item.status, item.hidden_reason, item.ended_at = "hidden", reason, now
            elif action == "restore" and item.status == "hidden":
                item.status, item.hidden_reason, item.ended_at = "published", None, None
        else:
            q = await question(session, target_id)
            if target_kind == "answer" and action in ("hide", "restore"):
                q.answer_hidden = action == "hide"
            elif action == "hide":
                q.status, q.hidden_reason, q.ended_at = "hidden", reason, now
            elif action == "restore" and q.status == "hidden":
                q.status, q.hidden_reason, q.ended_at = "published", None, None
        reporters: list[UUID] = []
        if action in ("hide", "dismiss"):
            done = await session.execute(
                update(CommunityReport)
                .where(
                    CommunityReport.target_kind == target_kind,
                    CommunityReport.target_id == target_id,
                    CommunityReport.resolved_at.is_(None),
                )
                .values(resolved_at=now, resolution="hidden" if action == "hide" else "dismissed")
                .returning(CommunityReport.reporter_user_id)
            )
            reporters = list(done.scalars())
        await session.flush()
    return reporters


# --- retention --------------------------------------------------------------------------------


async def sweep(
    session: AsyncSession, *, story_days: int, removed_days: int, now: datetime
) -> tuple[int, list[UUID], int]:
    """Returns rows removed, photos to delete, and complaints open past 24 hours."""
    ended = now - timedelta(days=removed_days)
    async with system_context(session):
        stale = (
            await session.scalars(
                select(RepairStory).where(
                    or_(
                        RepairStory.ended_at < ended,
                        RepairStory.published_at < now - timedelta(days=story_days),
                        (RepairStory.status == "awaiting_consent")
                        & (RepairStory.created_at < ended),
                    )
                )
            )
        ).all()
        photos = [p for s in stale for p in (s.before_photo_id, s.after_photo_id) if p]
        if stale:
            await session.execute(
                delete(RepairStory).where(RepairStory.id.in_([s.id for s in stale]))
            )
        gone = await session.execute(
            delete(Question).where(Question.ended_at < ended).returning(Question.id)
        )
        removed = len(stale) + len(gone.scalars().all())
        await session.execute(delete(ViewSeen).where(ViewSeen.day < (now - timedelta(2)).date()))
        overdue = await session.scalar(
            select(func.count())
            .select_from(CommunityReport)
            .where(
                CommunityReport.resolved_at.is_(None),
                CommunityReport.created_at < now - ACK_WINDOW,
            )
        )
    return removed, photos, overdue or 0
