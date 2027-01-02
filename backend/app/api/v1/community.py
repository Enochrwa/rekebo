"""Community (Sprint 31, ADR-0048): repair stories, public questions, saves, helpful marks,
view counts and share cards. A composition router: it decides who may do what and joins the
community, tickets, social, arrivals, businesses, catalog, media and notifications facades."""

from base64 import b64decode
from collections.abc import Iterable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessCtx,
    BusinessPrincipal,
    CurrentPrincipal,
    IpHash,
    OptionalPrincipal,
    StaffPrincipal,
    get_settings_dep,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import AppError, Conflict, NotFound
from app.core.idempotency import begin_idempotent
from app.core.pagination import decode_cursor, encode_cursor
from app.core.storage import PUBLIC
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.arrivals import service as arrivals
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.community import schemas as s
from app.modules.community import service as community
from app.modules.community.service import card
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.social import service as social
from app.modules.tickets import service as tickets

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(get_settings_dep)]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
IdemKey = Annotated[str, Header(alias="Idempotency-Key")]
Members = Annotated[
    BusinessPrincipal, Depends(require_membership("owner", "manager", "technician"))
]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Staff = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
# A public view count below this is not shown: a tiny number says more about who than how many.
SHOWN_FROM = 5
# A 1x1 transparent GIF, for counting views on pages that run no JavaScript.
PIXEL = b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")


def _enabled(settings: SettingsDep) -> None:
    if not settings.social_on:
        raise NotFound("community.disabled")


Enabled = [Depends(_enabled)]


def _cursor(raw: str | None) -> community.Cursor | None:
    decoded = decode_cursor(raw)
    if decoded is None:
        return None
    try:
        return datetime.fromisoformat(decoded["at"]), UUID(decoded["id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def _encode(at: datetime, item_id: UUID) -> str:
    return encode_cursor({"at": at.isoformat(), "id": str(item_id)})


async def _notify(
    session: AsyncSession, user_ids: Iterable[UUID], kind: str, params: dict[str, object], key: str
) -> None:
    async with system_context(session):
        for user_id in user_ids:
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind=kind,
                params=params,
                dedupe_key=f"{kind}:{key}:{user_id}",
            )


def _user_of(customer_ref: str) -> UUID | None:
    return UUID(customer_ref[2:]) if customer_ref.startswith("u:") else None


# --- what can be discussed --------------------------------------------------------------------


async def _subject(session: AsyncSession, kind: str, subject_id: UUID) -> tuple[UUID, str]:
    """(shop, title) of something anyone may see right now, or 404."""
    found: tuple[UUID, str] | None = None
    if kind == "post":
        post = await social.find_post(session, subject_id)
        if post and post.status == "published":
            found = post.business_id, post.body[:80]
    elif kind == "arrival":
        arrival = await arrivals.find(session, subject_id)
        if arrival and arrival.status == "published":
            found = arrival.business_id, arrival.title
    else:
        story = await community.story(session, subject_id)
        if story.status == "published":
            found = story.business_id, story.title
    if found:
        shop = await businesses.get_business(session, found[0])
        if shop.status == "active":
            return found
    raise NotFound("community.subject_not_found")


async def _titles(
    session: AsyncSession, rows: list[community.Question]
) -> dict[tuple[str, UUID], str]:
    out: dict[tuple[str, UUID], str] = {}
    for key in {(q.subject_kind, q.subject_id) for q in rows}:
        try:
            out[key] = (await _subject(session, *key))[1]
        except NotFound:
            out[key] = ""
    return out


def _answer(q: community.Question) -> s.AnswerOut | None:
    if q.answer_body is None or q.answered_at is None or q.answer_hidden:
        return None
    return s.AnswerOut(body=q.answer_body, answered_at=q.answered_at)


# --- stories, public --------------------------------------------------------------------------


def _largest(variants: dict[str, dict[str, object]]) -> s.StoryPhotoOut | None:
    for name in ("w960", "w480", "w1600"):
        if name in variants:
            return s.StoryPhotoOut.model_validate(variants[name])
    return None


async def _public_stories(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[community.RepairStory],
    lang: str,
) -> list[s.StoryOut]:
    if not rows:
        return []
    shops = await businesses.public_summaries(
        session, ctx, list({r.business_id for r in rows}), lang=lang
    )
    names = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({r.category_id for r in rows}))
    }
    ids = [p for r in rows for p in (r.before_photo_id, r.after_photo_id) if p]
    assets = await media.public_assets(session, ids)
    helpful = await community.helpful_counts(session, "story", [r.id for r in rows])
    out = []
    for r in rows:
        shop = shops.get(r.business_id)
        before, after = (
            _largest(media.public_variants(ctx.media, assets[i])) if i in assets else None
            for i in (r.before_photo_id, r.after_photo_id)
        )
        if shop is None or before is None or after is None or r.published_at is None:
            continue
        out.append(
            s.StoryOut(
                id=r.id,
                shop=s.ShopRefOut.model_validate(
                    {k: shop[k] for k in ("id", "name", "slug", "verification_tier")}
                ),
                title=r.title,
                body=r.body,
                lang=r.lang,
                category_name=names.get(r.category_id, ""),
                before=before,
                after=after,
                published_at=r.published_at,
                helpful=helpful.get(r.id, 0),
            )
        )
    return out


async def _story_page(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    lang: str,
    limit: int,
    cursor: str | None,
    business_id: UUID | None = None,
    category_id: UUID | None = None,
) -> s.StoryPage:
    rows = await community.published_stories(
        session,
        business_id=business_id,
        category_id=category_id,
        cursor=_cursor(cursor),
        limit=limit + 1,
    )
    page = rows[:limit]
    last = page[-1] if len(rows) > limit else None
    return s.StoryPage(
        items=await _public_stories(session, ctx, page, lang),
        next_cursor=_encode(last.published_at, last.id) if last and last.published_at else None,
    )


@router.get("/public/stories", response_model=s.StoryPage, tags=["community"], dependencies=Enabled)
async def stories(
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=30)] = 12,
    category_id: UUID | None = None,
) -> s.StoryPage:
    return await _story_page(session, ctx, lang, limit, cursor, category_id=category_id)


@router.get(
    "/public/story-categories",
    response_model=s.StoryCategoryList,
    tags=["community"],
    dependencies=Enabled,
    summary="Kinds of repair that have stories",
)
async def story_categories(session: DbSession, lang: LangQ = "rw") -> s.StoryCategoryList:
    ids = await community.story_category_ids(session)
    found = {c.id: c for c in await catalog.get_categories(session, ids)}
    return s.StoryCategoryList(
        items=[
            s.StoryCategoryOut(id=i, name=catalog.category_name(found[i], lang))
            for i in ids
            if i in found
        ]
    )


@router.get(
    "/public/stories/{story_id}",
    response_model=s.StoryOut,
    tags=["community"],
    dependencies=Enabled,
)
async def public_story(
    story_id: UUID, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> s.StoryOut:
    row = await community.story(session, story_id)
    found = await _public_stories(session, ctx, [row], lang) if row.status == "published" else []
    if not found:
        raise NotFound("community.story_not_found")
    return found[0]


@router.get(
    "/public/businesses/{slug}/stories",
    response_model=s.StoryPage,
    tags=["community"],
    dependencies=Enabled,
)
async def shop_public_stories(
    slug: str,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
    limit: Annotated[int, Query(ge=1, le=20)] = 6,
) -> s.StoryPage:
    shop = await businesses.resolve_public(session, slug)
    return await _story_page(session, ctx, lang, limit, None, shop.id)


# --- stories, the shop ------------------------------------------------------------------------


async def _own_stories(
    session: AsyncSession,
    ctx: businesses.BusinessContext,
    rows: list[community.RepairStory],
    lang: str,
) -> list[s.OwnStoryOut]:
    if not rows:
        return []
    shops = await businesses.public_summaries(
        session, ctx, list({r.business_id for r in rows}), lang=lang
    )
    ids = [r.id for r in rows]
    views = await community.view_counts(session, "story", ids)
    helpful = await community.helpful_counts(session, "story", ids)
    _, words = community.consent_words(lang)
    out = []
    for r in rows:
        published = r.before_photo_id is not None
        wanted = [
            p
            for p in (
                (r.before_photo_id, r.after_photo_id)
                if published
                else (r.before_media_id, r.after_media_id)
            )
            if p
        ]
        # Private evidence is shown only while the question is open.
        show = published or r.status == "awaiting_consent"
        signed = (
            {a["id"]: a for a in await media.private_assets(session, ctx.media, wanted)}
            if show
            else {}
        )
        before, after = (
            _largest(signed[i]["variants"]) if i in signed else None  # type: ignore[arg-type]
            for i in (wanted if len(wanted) == 2 else (r.before_media_id, r.after_media_id))
        )
        shop = shops.get(r.business_id)
        out.append(
            s.OwnStoryOut(
                id=r.id,
                shop_name=str(shop["name"]) if shop else "",
                title=r.title,
                body=r.body,
                lang=r.lang,
                status=r.status,
                before=before,
                after=after,
                created_at=r.created_at,
                published_at=r.published_at,
                hidden_reason=r.hidden_reason,
                views=views.get(r.id, 0),
                helpful=helpful.get(r.id, 0),
                content_hash=community.content_hash(r),
                consent_version=community.CONSENT_VERSION,
                consent_text=words,
            )
        )
    return out


@router.get(
    "/businesses/{business_id}/story-candidates",
    response_model=s.CandidateList,
    tags=["community"],
    dependencies=Enabled,
    summary="Finished repairs a story could be told about",
)
async def story_candidates(
    business_id: UUID,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    lang: LangQ = "rw",
) -> s.CandidateList:
    shop = await businesses.get_business(session, business_id)
    can = shop.status == "active" and shop.verification_tier in social.POSTING_TIERS
    taken = await community.ticket_ids_with_story(session, business_id)
    rows = await tickets.shop_page(
        session, business_id=business_id, statuses=("ready", "collected"), before=None, limit=50
    )
    names = {
        c.id: catalog.category_name(c, lang)
        for c in await catalog.get_categories(session, list({t.category_id for t in rows}))
    }
    out = []
    for ticket in rows:
        if ticket.id in taken or _user_of(ticket.customer_ref) is None:
            continue
        links = await tickets.photo_links(session, ticket.id)
        if len(links) < 2:
            continue
        signed = {
            a["id"]: a
            for a in await media.private_assets(session, ctx.media, [x.media_id for x in links])
        }
        photos = [
            s.CandidatePhotoOut(id=x.id, stage=x.stage, photo=found)
            for x in links
            if x.media_id in signed and (found := _largest(signed[x.media_id]["variants"]))  # type: ignore[arg-type]
        ]
        out.append(
            s.CandidateOut(
                ticket_id=ticket.id,
                code=ticket.public_code,
                category_name=names.get(ticket.category_id, ""),
                photos=photos,
            )
        )
    return s.CandidateList(items=out, can_publish=can)


@router.get(
    "/businesses/{business_id}/stories",
    response_model=s.OwnStoryList,
    tags=["community"],
    dependencies=Enabled,
)
async def shop_stories(
    business_id: UUID, who: Members, session: DbSession, ctx: BusinessCtx, lang: LangQ = "rw"
) -> s.OwnStoryList:
    rows = await community.stories_of(session, business_id=business_id)
    return s.OwnStoryList(items=await _own_stories(session, ctx, rows, lang))


@router.get(
    "/businesses/{business_id}/community-summary",
    response_model=s.ShopCommunitySummaryOut,
    tags=["community"],
    dependencies=Enabled,
    summary="What waits for the shop, and how its stories are doing",
)
async def community_summary(
    business_id: UUID, who: Members, session: DbSession
) -> s.ShopCommunitySummaryOut:
    return s.ShopCommunitySummaryOut(**await community.shop_summary(session, business_id))


@router.post(
    "/businesses/{business_id}/stories",
    response_model=s.OwnStoryOut,
    status_code=201,
    tags=["community"],
    dependencies=Enabled,
    summary="Ask a customer's consent to publish a before-and-after story",
)
async def create_story(
    business_id: UUID,
    body: s.StoryIn,
    who: Managers,
    session: DbSession,
    ctx: BusinessCtx,
    response: Response,
    key: IdemKey,
    lang: LangQ = "rw",
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{who.user_id}",
        fingerprint=f"story:{business_id}:{body.model_dump_json()}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    shop = await businesses.get_business(session, business_id)
    if shop.status != "active" or shop.verification_tier not in social.POSTING_TIERS:
        raise Conflict("community.verification_required")
    ticket = await tickets.shop_ticket(session, business_id, body.ticket_id)
    if ticket.status not in ("ready", "collected"):
        raise Conflict("community.repair_not_finished")
    customer = _user_of(ticket.customer_ref)
    if customer is None:
        raise Conflict("community.customer_has_no_account")
    links = {x.id: x.media_id for x in await tickets.photo_links(session, ticket.id)}
    before, after = links.get(body.before_photo_id), links.get(body.after_photo_id)
    if before is None or after is None or before == after:
        raise AppError("community.pick_two_photos", status=422, title="Pick two repair photos")
    row = await community.create_story(
        session,
        business_id=business_id,
        ticket_id=ticket.id,
        customer_ref=ticket.customer_ref,
        author_user_id=who.user_id,
        category_id=ticket.category_id,
        title=body.title,
        body=body.body,
        lang=body.lang,
        before_media_id=before,
        after_media_id=after,
        now=utcnow(),
    )
    await _notify(
        session,
        [customer],
        "community.story_request",
        {"story_id": str(row.id), "shop": shop.name, "title": row.title},
        str(row.id),
    )
    await audit.record(
        session,
        action="story.requested",
        entity_type="repair_story",
        entity_id=row.id,
        actor_user_id=who.user_id,
        meta={"business_id": str(business_id)},
    )
    out = (await _own_stories(session, ctx, [row], lang))[0]
    await handle.complete(201, out.model_dump(mode="json"))
    return out


@router.delete("/businesses/{business_id}/stories/{story_id}", status_code=204, tags=["community"])
async def delete_story(
    business_id: UUID, story_id: UUID, who: Managers, session: DbSession, ctx: BusinessCtx
) -> Response:
    """Taking something down works even when the feature is off."""
    row = await community.story(session, story_id, lock=True)
    if row.business_id != business_id:
        raise NotFound("community.story_not_found")
    if row.status == "awaiting_consent":
        await community.delete_unanswered(session, row)
    else:
        photos = await community.end_story(session, row, "removed", now=utcnow())
        await media.delete_assets(session, ctx.media, photos)
    await audit.record(
        session,
        action="story.removed",
        entity_type="repair_story",
        entity_id=story_id,
        actor_user_id=who.user_id,
        meta={"business_id": str(business_id)},
    )
    return Response(status_code=204)


# --- stories, the customer --------------------------------------------------------------------


@router.get("/me/stories", response_model=s.OwnStoryList, tags=["community"])
async def my_stories(
    session: DbSession, ctx: BusinessCtx, me: CurrentPrincipal, lang: LangQ = "rw"
) -> s.OwnStoryList:
    rows = await community.stories_of(session, customer_ref=f"u:{me.user_id}")
    return s.OwnStoryList(items=await _own_stories(session, ctx, rows, lang))


async def _mine(session: AsyncSession, story_id: UUID, user_id: UUID) -> community.RepairStory:
    row = await community.story(session, story_id, lock=True)
    if row.customer_ref != f"u:{user_id}":
        raise NotFound("community.story_not_found")
    return row


@router.post(
    "/me/stories/{story_id}/consent",
    response_model=s.OwnStoryOut,
    tags=["community"],
    summary="Agree to, or refuse, publishing your repair",
)
async def consent(
    story_id: UUID,
    body: s.ConsentIn,
    session: DbSession,
    ctx: BusinessCtx,
    settings: SettingsDep,
    me: CurrentPrincipal,
    ip_hash: IpHash,
) -> s.OwnStoryOut:
    row = await _mine(session, story_id, me.user_id)
    community.check_consent(row, version=body.version, shown_hash=body.content_hash)
    if body.approve:
        if not settings.social_on:
            raise NotFound("community.disabled")
        copies = [
            await media.publish_copy(session, ctx.media, asset_id=i, now=utcnow())
            for i in (row.before_media_id, row.after_media_id)
        ]
        await community.publish(
            session,
            row,
            before_photo_id=copies[0].id,
            after_photo_id=copies[1].id,
            lang=body.lang,
            ip_hash=ip_hash,
            now=utcnow(),
        )
        if row.author_user_id:
            await _notify(
                session,
                [row.author_user_id],
                "community.story_published_for_shop",
                {"business_id": str(row.business_id), "title": row.title},
                str(row.id),
            )
    else:
        await community.end_story(session, row, "declined", now=utcnow())
    await audit.record(
        session,
        action="story.consented" if body.approve else "story.declined",
        entity_type="repair_story",
        entity_id=row.id,
        actor_user_id=me.user_id,
    )
    return (await _own_stories(session, ctx, [row], body.lang))[0]


@router.delete("/me/stories/{story_id}/consent", status_code=204, tags=["community"])
async def withdraw(
    story_id: UUID, session: DbSession, ctx: BusinessCtx, me: CurrentPrincipal
) -> Response:
    """Always possible, and the public photos go at once."""
    row = await _mine(session, story_id, me.user_id)
    if row.status in ("published", "hidden", "awaiting_consent"):
        photos = await community.end_story(session, row, "withdrawn", now=utcnow())
        await media.delete_assets(session, ctx.media, photos)
        await audit.record(
            session,
            action="story.withdrawn",
            entity_type="repair_story",
            entity_id=row.id,
            actor_user_id=me.user_id,
        )
    return Response(status_code=204)


# --- one thing's community --------------------------------------------------------------------


@router.get(
    "/public/community/{subject_kind}/{subject_id}",
    response_model=s.SubjectCommunityOut,
    tags=["community"],
    dependencies=Enabled,
    summary="Questions and marks on a post, an arrival or a story",
)
async def subject_community(
    subject_kind: s.SubjectKind,
    subject_id: UUID,
    session: DbSession,
    me: OptionalPrincipal,
) -> s.SubjectCommunityOut:
    await _subject(session, subject_kind, subject_id)
    viewer = me.user_id if me else None
    rows = await community.questions_on(
        session, subject_kind=subject_kind, subject_id=subject_id, viewer_id=viewer
    )
    marks = (
        await community.my_marks(
            session, user_id=viewer, subject_kind=subject_kind, subject_id=subject_id
        )
        if viewer
        else set()
    )
    counts = await community.helpful_counts(session, subject_kind, [subject_id])
    return s.SubjectCommunityOut(
        helpful=counts.get(subject_id, 0),
        helpful_by_me="helpful" in marks,
        saved_by_me="saved" in marks,
        questions=[
            s.PublicQuestionOut(
                id=q.id,
                body=q.body,
                created_at=q.created_at,
                mine=q.author_user_id == viewer,
                answer=_answer(q),
            )
            for q in rows
        ],
    )


@router.post(
    "/community/{subject_kind}/{subject_id}/questions",
    response_model=s.PublicQuestionOut,
    status_code=201,
    tags=["community"],
    dependencies=Enabled,
    summary="Ask a public question",
)
async def ask(
    subject_kind: s.SubjectKind,
    subject_id: UUID,
    body: s.QuestionIn,
    session: DbSession,
    me: CurrentPrincipal,
    response: Response,
    key: IdemKey,
) -> object:
    handle = await begin_idempotent(
        session,
        key=key,
        principal=f"u:{me.user_id}",
        fingerprint=f"question:{subject_id}:{body.body}",
    )
    if handle.replay:
        response.status_code = handle.replay.status_code
        return handle.replay.body
    business_id, _ = await _subject(session, subject_kind, subject_id)
    row = await community.ask(
        session,
        subject_kind=subject_kind,
        subject_id=subject_id,
        business_id=business_id,
        user_id=me.user_id,
        body=body.body,
        now=utcnow(),
    )
    async with system_context(session):
        team = await businesses.member_ids(session, business_id, roles=("owner", "manager"))
    await _notify(
        session,
        [u for u in team if u != me.user_id],
        "community.question_for_shop",
        {"business_id": str(business_id)},
        str(row.id),
    )
    out = s.PublicQuestionOut(
        id=row.id, body=row.body, created_at=row.created_at, mine=True, answer=None
    )
    await handle.complete(201, out.model_dump(mode="json"))
    return out


async def _thread_page(
    session: AsyncSession, rows: list[community.Question], limit: int
) -> s.ThreadList:
    page = rows[:limit]
    titles = await _titles(session, page)
    return s.ThreadList(
        items=[
            s.ThreadOut(
                id=q.id,
                subject_kind=q.subject_kind,
                subject_id=q.subject_id,
                subject_title=titles[(q.subject_kind, q.subject_id)],
                body=q.body,
                created_at=q.created_at,
                status=q.status,
                answer=_answer(q),
            )
            for q in page
        ],
        next_cursor=_encode(page[-1].created_at, page[-1].id) if len(rows) > limit else None,
    )


@router.get("/me/questions", response_model=s.ThreadList, tags=["community"])
async def my_questions(
    session: DbSession, me: CurrentPrincipal, cursor: str | None = None
) -> s.ThreadList:
    rows = await community.threads(session, user_id=me.user_id, cursor=_cursor(cursor), limit=21)
    return await _thread_page(session, rows, 20)


@router.delete("/me/questions/{question_id}", status_code=204, tags=["community"])
async def delete_question(question_id: UUID, session: DbSession, me: CurrentPrincipal) -> Response:
    await community.remove_question(
        session, user_id=me.user_id, question_id=question_id, now=utcnow()
    )
    return Response(status_code=204)


@router.get(
    "/businesses/{business_id}/questions",
    response_model=s.ThreadList,
    tags=["community"],
    dependencies=Enabled,
)
async def shop_questions(
    business_id: UUID, who: Members, session: DbSession, cursor: str | None = None
) -> s.ThreadList:
    rows = await community.threads(
        session, business_id=business_id, cursor=_cursor(cursor), limit=21
    )
    return await _thread_page(session, rows, 20)


@router.put(
    "/businesses/{business_id}/questions/{question_id}/answer",
    status_code=204,
    tags=["community"],
    dependencies=Enabled,
)
async def answer_question(
    business_id: UUID,
    question_id: UUID,
    body: s.ShopAnswerIn,
    who: Managers,
    session: DbSession,
) -> Response:
    row, first = await community.answer(
        session,
        business_id=business_id,
        question_id=question_id,
        user_id=who.user_id,
        body=body.body,
        now=utcnow(),
    )
    if first and row.author_user_id != who.user_id:
        await _notify(
            session,
            [row.author_user_id],
            "community.answer",
            {"subject_kind": row.subject_kind, "subject_id": str(row.subject_id)},
            str(row.id),
        )
    return Response(status_code=204)


# --- marks, views, share cards ----------------------------------------------------------------


async def _mark(
    session: AsyncSession, user_id: UUID, kind: str, subject_kind: str, subject_id: UUID, on: bool
) -> Response:
    if on:
        await _subject(session, subject_kind, subject_id)
        if kind == "saved" and subject_kind == "arrival":
            raise Conflict("community.save_the_arrival")  # arrivals have their own saved list
    await community.set_mark(
        session,
        user_id=user_id,
        subject_kind=subject_kind,
        subject_id=subject_id,
        kind=kind,
        on=on,
    )
    return Response(status_code=204)


@router.put(
    "/me/marks/{kind}/{subject_kind}/{subject_id}",
    status_code=204,
    tags=["community"],
    dependencies=Enabled,
)
async def mark(
    kind: s.MarkKind,
    subject_kind: s.SubjectKind,
    subject_id: UUID,
    session: DbSession,
    me: CurrentPrincipal,
) -> Response:
    return await _mark(session, me.user_id, kind, subject_kind, subject_id, True)


@router.delete("/me/marks/{kind}/{subject_kind}/{subject_id}", status_code=204, tags=["community"])
async def unmark(
    kind: s.MarkKind,
    subject_kind: s.SubjectKind,
    subject_id: UUID,
    session: DbSession,
    me: CurrentPrincipal,
) -> Response:
    return await _mark(session, me.user_id, kind, subject_kind, subject_id, False)


@router.get("/me/saved", response_model=s.SavedList, tags=["community"])
async def my_saved(
    session: DbSession, ctx: BusinessCtx, me: CurrentPrincipal, lang: LangQ = "rw"
) -> s.SavedList:
    found = []
    for kind, subject_id in await community.saved(session, me.user_id):
        try:
            business_id, title = await _subject(session, kind, subject_id)
        except NotFound:
            continue
        found.append((kind, subject_id, business_id, title))
    shops = await businesses.public_summaries(session, ctx, list({f[2] for f in found}), lang=lang)
    return s.SavedList(
        items=[
            s.SavedOut(
                subject_kind=kind,
                subject_id=subject_id,
                title=title,
                shop_name=str(shops[business_id]["name"]),
                shop_slug=str(shops[business_id]["slug"]),
            )
            for kind, subject_id, business_id, title in found
            if business_id in shops
        ]
    )


@router.get(
    "/public/views/{subject_kind}/{subject_id}",
    tags=["community"],
    dependencies=Enabled,
    response_class=Response,
    summary="Count one view (a 1x1 image, so pages without JavaScript can use it)",
)
async def view_pixel(
    subject_kind: s.SubjectKind,
    subject_id: UUID,
    session: DbSession,
    ip_hash: IpHash,
    user_agent: Annotated[str | None, Header(alias="User-Agent")] = None,
) -> Response:
    await _subject(session, subject_kind, subject_id)
    await community.count_view(
        session,
        subject_kind=subject_kind,
        subject_id=subject_id,
        visitor=f"{ip_hash}:{(user_agent or '')[:120]}",
        now=utcnow(),
    )
    return Response(PIXEL, media_type="image/gif", headers={"Cache-Control": "no-store"})


async def _post_views(session: AsyncSession, business_id: UUID) -> dict[UUID, int]:
    posts = await social.shop_posts(session, business_id, limit=30, published_only=True)
    return await community.view_counts(session, "post", [p.id for p in posts])


@router.get(
    "/public/businesses/{slug}/post-views",
    response_model=s.ViewCounts,
    tags=["community"],
    dependencies=Enabled,
)
async def public_post_views(slug: str, session: DbSession) -> s.ViewCounts:
    shop = await businesses.resolve_public(session, slug)
    found = await _post_views(session, shop.id)
    return s.ViewCounts(counts={i: n for i, n in found.items() if n >= SHOWN_FROM})


@router.get(
    "/businesses/{business_id}/post-views",
    response_model=s.ViewCounts,
    tags=["community"],
    dependencies=Enabled,
)
async def shop_post_views(business_id: UUID, who: Members, session: DbSession) -> s.ViewCounts:
    return s.ViewCounts(counts=await _post_views(session, business_id))


CARD_WORDS = {
    "rw": {
        "story": "Byasanwe",
        "arrival": "Ibishya",
        "post": "Amakuru y'iduka",
        "before": "Mbere",
        "after": "Nyuma",
    },
    "en": {
        "story": "Repaired",
        "arrival": "New arrival",
        "post": "Shop news",
        "before": "Before",
        "after": "After",
    },
    "fr": {
        "story": "Réparé",
        "arrival": "Nouveauté",
        "post": "Nouvelles",
        "before": "Avant",
        "after": "Après",
    },
}


@router.get(
    "/public/share-cards/{subject_kind}/{subject_id}",
    tags=["community"],
    dependencies=Enabled,
    response_class=Response,
    summary="A picture to share on a WhatsApp status",
)
async def share_card(
    subject_kind: s.SubjectKind,
    subject_id: UUID,
    session: DbSession,
    ctx: BusinessCtx,
    settings: SettingsDep,
    lang: LangQ = "rw",
) -> Response:
    business_id, title = await _subject(session, subject_kind, subject_id)
    shop = await businesses.get_business(session, business_id)
    photo_ids: list[UUID] = []
    if subject_kind == "story":
        story = await community.story(session, subject_id)
        photo_ids = [p for p in (story.before_photo_id, story.after_photo_id) if p]
    elif subject_kind == "arrival":
        item = await arrivals.find(session, subject_id)
        photo_ids = list(item.photo_ids[:1]) if item else []
    else:
        post = await social.find_post(session, subject_id)
        photo_ids = list(post.photo_ids[:1]) if post else []
    assets = await media.public_assets(session, photo_ids)
    photos = []
    for i in photo_ids:
        if i not in assets:
            continue
        variants = assets[i].variants
        best = variants.get("w960") or max(variants.values(), key=lambda v: int(str(v["width"])))
        photos.append(
            await ctx.media.storage.read(
                bucket=PUBLIC,
                key=str(best["key"]),
                max_bytes=ctx.media.settings.media_max_upload_bytes,
            )
        )
    words = CARD_WORDS[lang]
    picture = card.render(
        card.CardText(
            eyebrow=words[subject_kind],
            title=title,
            shop=shop.name,
            seed=shop.slug,
            address=f"{settings.web_public_url.split('://')[-1].rstrip('/')}/{shop.slug}",
        ),
        photos,
        [words["before"], words["after"]] if subject_kind == "story" else [],
    )
    # Short cache: a withdrawn story must stop being served quickly.
    return Response(picture, media_type="image/jpeg", headers={"Cache-Control": "max-age=60"})


# --- blocks and reports -----------------------------------------------------------------------


@router.post("/me/blocks/{question_id}", status_code=204, tags=["community"])
async def block_person(question_id: UUID, session: DbSession, me: CurrentPrincipal) -> Response:
    await community.block(session, question_id=question_id, user_id=me.user_id)
    return Response(status_code=204)


def _blocks_out(rows: list[community.Block]) -> s.BlockList:
    return s.BlockList(
        items=[s.BlockOut(id=b.id, note=b.note, created_at=b.created_at) for b in rows]
    )


@router.get("/me/blocks", response_model=s.BlockList, tags=["community"])
async def my_blocks(session: DbSession, me: CurrentPrincipal) -> s.BlockList:
    return _blocks_out(await community.blocks(session, user_id=me.user_id))


@router.delete("/me/blocks/{block_id}", status_code=204, tags=["community"])
async def unblock_person(block_id: UUID, session: DbSession, me: CurrentPrincipal) -> Response:
    await community.unblock(session, block_id=block_id, user_id=me.user_id)
    return Response(status_code=204)


@router.post("/businesses/{business_id}/blocks/{question_id}", status_code=204, tags=["community"])
async def shop_block(
    business_id: UUID, question_id: UUID, who: Managers, session: DbSession
) -> Response:
    await community.block(session, question_id=question_id, business_id=business_id)
    return Response(status_code=204)


@router.get("/businesses/{business_id}/blocks", response_model=s.BlockList, tags=["community"])
async def shop_blocks(business_id: UUID, who: Managers, session: DbSession) -> s.BlockList:
    return _blocks_out(await community.blocks(session, business_id=business_id))


@router.delete("/businesses/{business_id}/blocks/{block_id}", status_code=204, tags=["community"])
async def shop_unblock(
    business_id: UUID, block_id: UUID, who: Managers, session: DbSession
) -> Response:
    await community.unblock(session, block_id=block_id, business_id=business_id)
    return Response(status_code=204)


@router.post(
    "/community/reports",
    response_model=s.CommunityReportOut,
    status_code=201,
    tags=["community"],
    dependencies=Enabled,
)
async def report(
    body: s.CommunityReportIn, session: DbSession, me: CurrentPrincipal
) -> s.CommunityReportOut:
    filed = await community.report(
        session,
        target_kind=body.target_kind,
        target_id=body.target_id,
        reason=body.reason,
        user_id=me.user_id,
        now=utcnow(),
    )
    await _notify(session, [me.user_id], "community.report_received", {}, str(filed.id))
    return s.CommunityReportOut(acknowledged_at=filed.acknowledged_at)


# --- staff ------------------------------------------------------------------------------------


async def _target_text(session: AsyncSession, kind: str, target_id: UUID) -> str:
    try:
        if kind == "story":
            story = await community.story(session, target_id)
            return f"{story.title}\n{story.body}"
        q = await community.question(session, target_id)
        return (q.answer_body or "") if kind == "answer" else q.body
    except NotFound:
        return ""


@router.get("/admin/community", response_model=s.ModerationList, tags=["admin"])
async def moderation_queue(who: Staff, session: DbSession) -> s.ModerationList:
    now = utcnow()
    grouped: dict[tuple[str, UUID], list[community.CommunityReport]] = {}
    for row in await community.open_reports(session):
        grouped.setdefault((row.target_kind, row.target_id), []).append(row)
    hidden = {(k, i): (text, at) for k, i, text, at in await community.hidden_targets(session)}
    items = [
        s.ModerationItemOut(
            target_kind=kind,
            target_id=target_id,
            text=await _target_text(session, kind, target_id),
            reasons=sorted({r.reason for r in rows}),
            first_reported_at=rows[0].created_at,
            overdue=now - rows[0].created_at > community.ACK_WINDOW,
            hidden=(kind, target_id) in hidden,
        )
        for (kind, target_id), rows in grouped.items()
    ]
    items += [
        s.ModerationItemOut(
            target_kind=kind,
            target_id=target_id,
            text=text,
            reasons=[],
            first_reported_at=at,
            overdue=False,
            hidden=True,
        )
        for (kind, target_id), (text, at) in hidden.items()
        if (kind, target_id) not in grouped
    ]
    return s.ModerationList(items=items)


@router.post("/admin/community/{target_kind}/{target_id}", status_code=204, tags=["admin"])
async def moderate(
    target_kind: s.TargetKind,
    target_id: UUID,
    body: s.CommunityModerationIn,
    who: Staff,
    session: DbSession,
) -> Response:
    reporters = await community.moderate(
        session,
        target_kind=target_kind,
        target_id=target_id,
        action=body.action,
        reason=body.reason,
        now=utcnow(),
    )
    if reporters:
        await _notify(session, reporters, "community.report_closed", {}, str(target_id))
    await audit.record(
        session,
        action=f"community.{body.action}",
        entity_type=target_kind,
        entity_id=target_id,
        actor_user_id=who.user_id,
        actor_type="admin",
    )
    return Response(status_code=204)
