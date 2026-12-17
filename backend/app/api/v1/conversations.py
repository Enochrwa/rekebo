"""Conversations API (Sprint 6B): customer side, shop side and moderation.

A composition router like `quotes.py`. The customer side needs a signed-in account or a verified
guest session: a tracking link alone never reads or writes a thread, because links get forwarded."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessPrincipal,
    OptionalPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.api.v1 import chat
from app.api.v1.quotes import _who
from app.core.clock import utcnow
from app.core.errors import AppError, NotFound
from app.core.idempotency import begin_idempotent
from app.core.pagination import decode_cursor, encode_cursor
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.businesses import service as businesses
from app.modules.conversations import service
from app.modules.conversations.schemas import (
    ChatPhotoIn,
    ChatPhotoUploadOut,
    ConversationOut,
    ConversationPage,
    ConversationStartIn,
    MessageIn,
    MessageOut,
    MessagePage,
    MessagePhotoOut,
    MessageReportIn,
    MessageReportItemOut,
    MessageReportOut,
    MessageReportPage,
    MessageResolveIn,
    ModerationMessageOut,
    ModerationThreadOut,
    QuickRepliesOut,
    QuickReplyOut,
    ReadIn,
    SavedReplyIn,
    SavedReplyOut,
    ShopConversationStartIn,
    UnreadOut,
)
from app.modules.media import service as media
from app.modules.quotes import service as quotes
from app.modules.reviews import service as reviews

router = APIRouter(tags=["conversations"])
IdemHeader = Annotated[str, Header(alias="Idempotency-Key")]
GuestHeader = Annotated[str | None, Header(alias="X-Guest-Token")]
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Limit = Annotated[int, Query(ge=1, le=100)]
Members = Annotated[BusinessPrincipal, Depends(require_membership())]
Moderators = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]


def _quotes_ctx(request: Request) -> quotes.QuotesContext:
    ctx: quotes.QuotesContext = request.app.state.quotes
    return ctx


def _media_ctx(request: Request) -> media.MediaContext:
    ctx: media.MediaContext = request.app.state.media
    return ctx


QuotesCtx = Annotated[quotes.QuotesContext, Depends(_quotes_ctx)]
MediaCtx = Annotated[media.MediaContext, Depends(_media_ctx)]


def _before(cursor: str | None) -> tuple[datetime, UUID] | None:
    decoded = decode_cursor(cursor)
    if not decoded:
        return None
    try:
        return datetime.fromisoformat(decoded["at"]), UUID(decoded["id"])
    except (KeyError, ValueError, TypeError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def _before_seq(cursor: str | None) -> int | None:
    decoded = decode_cursor(cursor)
    if not decoded:
        return None
    try:
        return int(decoded["seq"])
    except (KeyError, ValueError, TypeError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc


def _page_cursor(rows: list[Any], limit: int) -> str | None:
    if len(rows) <= limit:
        return None
    last = rows[limit - 1]
    return encode_cursor({"at": last.last_message_at.isoformat(), "id": str(last.id)})


async def _one(
    session: AsyncSession, conversation: Any, *, side: str, unread: int, lang: str
) -> ConversationOut:
    rows = await chat.views(
        session, [conversation], side=side, unread={conversation.id: unread}, lang=lang
    )
    return rows[0]


async def _message_page(
    session: AsyncSession,
    ctx: media.MediaContext,
    conversation_id: UUID,
    *,
    side: str,
    cursor: str | None,
    after_seq: int | None,
    limit: int,
) -> MessagePage:
    rows = await service.messages(
        session,
        conversation_id,
        before_seq=_before_seq(cursor),
        after_seq=after_seq,
        limit=limit + 1,
    )
    page = rows[:limit]
    more = len(rows) > limit and after_seq is None
    return MessagePage(
        items=await chat.message_views(session, ctx, page, side=side),
        next_cursor=encode_cursor({"seq": page[-1].seq}) if more else None,
    )


async def _send(
    session: AsyncSession,
    ctx: media.MediaContext,
    request: Request,
    conversation: Any,
    *,
    sender: service.Sender,
    body: MessageIn,
    key: str,
    principal: str,
    owner: tuple[UUID | None, str | None],
) -> JSONResponse:
    """`owner` = (user id, guest ref) that must have uploaded the attached photos."""
    handle = await begin_idempotent(
        session,
        key=key,
        principal=principal[:80],
        fingerprint=f"POST message|{conversation.id}|{body.model_dump_json()}",
    )
    if handle.replay is not None:
        found = await service.message_in(session, conversation, UUID(handle.replay.body["id"]))
        out = (await chat.message_views(session, ctx, [found], side=sender.side))[0]
        return JSONResponse(out.model_dump(mode="json"), status_code=handle.replay.status_code)
    photos = list(dict.fromkeys(body.photo_media_ids))
    if photos:
        await media.ready_request_photos(
            session, photos, user_id=owner[0], guest_ref=owner[1], purpose="message_photo"
        )
    now = utcnow()
    message = await service.send(
        session,
        request.app.state.settings,
        conversation,
        sender=sender,
        draft=service.Draft(
            body=body.body, quick_reply=body.quick_reply, photo_media_ids=tuple(photos)
        ),
        closed=await chat.closed_for(session, conversation, sender.side, now),
        now=now,
    )
    await handle.complete(201, {"id": str(message.id)})
    out = (await chat.message_views(session, ctx, [message], side=sender.side))[0]
    return JSONResponse(out.model_dump(mode="json"), status_code=201)


def _quick_replies(side: str, lang: str, saved: list[Any]) -> QuickRepliesOut:
    return QuickRepliesOut(
        built_in=[
            QuickReplyOut(key=key, text=service.quick_reply_body(side, key, lang) or key)
            for key in service.QUICK_REPLIES[side]
        ],
        saved=[SavedReplyOut(id=r.id, body=r.body) for r in saved],
    )


# --- photos -----------------------------------------------------------------------------------


async def _uploader(
    session: AsyncSession, ctx: Any, principal: Any, guest: str | None
) -> tuple[UUID | None, str | None]:
    """(user id, guest ref) for someone about to attach a photo: a signed-in person on either side
    of a thread, or a phone-verified guest."""
    if principal is not None:
        return principal.user_id, None
    return None, await _who(session, ctx, None, guest)


@router.post(
    "/conversations/photos",
    status_code=201,
    response_model=ChatPhotoUploadOut,
    summary="Start a chat photo upload",
    description="PUT the bytes to `url` with `headers`, then call the `complete` endpoint.",
)
async def start_photo(
    body: ChatPhotoIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    media_ctx: MediaCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> ChatPhotoUploadOut:
    user_id, guest_ref = await _uploader(session, quotes_ctx, principal, guest)
    created = await media.create_upload(
        session,
        media_ctx,
        user_id=user_id,
        guest_ref=guest_ref,
        purpose="message_photo",
        content_type=body.content_type,
        size_bytes=body.size_bytes,
        now=utcnow(),
    )
    return ChatPhotoUploadOut(
        id=created.asset.id,
        method="PUT",
        url=created.upload.url,
        headers=created.upload.headers,
        max_bytes=created.max_bytes,
    )


@router.post("/conversations/photos/{media_id}/complete", response_model=MessagePhotoOut)
async def complete_photo(
    media_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    media_ctx: MediaCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> MessagePhotoOut:
    user_id, guest_ref = await _uploader(session, quotes_ctx, principal, guest)
    asset = await media.complete_upload(
        session,
        media_ctx,
        asset_id=media_id,
        user_id=user_id,
        guest_ref=guest_ref,
        now=utcnow(),
        chat=True,
    )
    variants = await media.signed_variants(media_ctx, asset)
    return MessagePhotoOut(id=asset.id, variants={k: str(v["url"]) for k, v in variants.items()})


# --- customer ---------------------------------------------------------------------------------


@router.post(
    "/conversations",
    response_model=ConversationOut,
    summary="Open the chat with one shop about my request",
)
async def start(
    body: ConversationStartIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> ConversationOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    request, facts, _ = await chat.thread_facts(session, body.request_id, body.business_id)
    if request.customer_ref != ref:
        raise NotFound("request.not_found")
    conversation = await service.find_pair(session, body.request_id, body.business_id)
    if conversation is None:
        reason = service.closed_reason("customer", facts, utcnow())
        if reason is not None:
            raise AppError(
                "conversation.closed",
                status=409,
                title="This chat is closed",
                extra={"reason": reason},
            )
        conversation = await service.open_thread(
            session,
            request_id=body.request_id,
            business_id=body.business_id,
            customer_ref=ref,
            lang=request.lang,
        )
    unread = await service.customer_unread(session, ref, [conversation.id])
    return await _one(
        session, conversation, side="customer", unread=unread.get(conversation.id, 0), lang=lang
    )


@router.get("/conversations", response_model=ConversationPage, summary="My chats")
async def my_threads(
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    request_id: UUID | None = None,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> ConversationPage:
    ref = await _who(session, quotes_ctx, principal, guest)
    rows = await service.threads(
        session,
        customer_ref=ref,
        request_id=request_id,
        before=_before(cursor),
        limit=limit + 1,
    )
    unread = await service.customer_unread(session, ref)
    return ConversationPage(
        items=await chat.views(session, rows[:limit], side="customer", unread=unread, lang=lang),
        next_cursor=_page_cursor(rows, limit),
        unread_total=sum(unread.values()),
    )


@router.get("/conversations/unread", response_model=UnreadOut)
async def my_unread(
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> UnreadOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    unread = await service.customer_unread(session, ref)
    return UnreadOut(unread=sum(unread.values()), threads=len(unread))


@router.get("/conversations/quick-replies", response_model=QuickRepliesOut)
async def customer_quick_replies(lang: LangQ = "rw") -> QuickRepliesOut:
    return _quick_replies("customer", lang, [])


@router.get("/conversations/{conversation_id}", response_model=ConversationOut)
async def my_thread(
    conversation_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    lang: LangQ = "rw",
) -> ConversationOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    conversation = await service.get_for_customer(session, ref, conversation_id)
    unread = await service.customer_unread(session, ref, [conversation_id])
    return await _one(
        session, conversation, side="customer", unread=unread.get(conversation_id, 0), lang=lang
    )


@router.get("/conversations/{conversation_id}/messages", response_model=MessagePage)
async def my_messages(
    conversation_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    media_ctx: MediaCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
    cursor: str | None = None,
    after_seq: Annotated[int | None, Query(ge=0)] = None,
    limit: Limit = 30,
) -> MessagePage:
    ref = await _who(session, quotes_ctx, principal, guest)
    await service.get_for_customer(session, ref, conversation_id)
    return await _message_page(
        session,
        media_ctx,
        conversation_id,
        side="customer",
        cursor=cursor,
        after_seq=after_seq,
        limit=limit,
    )


@router.post(
    "/conversations/{conversation_id}/messages", status_code=201, response_model=MessageOut
)
async def customer_send(
    conversation_id: UUID,
    body: MessageIn,
    request: Request,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    media_ctx: MediaCtx,
    principal: OptionalPrincipal,
    idempotency_key: IdemHeader,
    guest: GuestHeader = None,
) -> JSONResponse:
    ref = await _who(session, quotes_ctx, principal, guest)
    conversation = await service.get_for_customer(session, ref, conversation_id)
    user_id = principal.user_id if principal else None
    return await _send(
        session,
        media_ctx,
        request,
        conversation,
        sender=service.Sender("customer", ref, user_id),
        body=body,
        key=idempotency_key,
        principal=ref,
        owner=(user_id, None if user_id else ref),
    )


@router.post("/conversations/{conversation_id}/read", status_code=204)
async def customer_read(
    conversation_id: UUID,
    body: ReadIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> Response:
    ref = await _who(session, quotes_ctx, principal, guest)
    conversation = await service.get_for_customer(session, ref, conversation_id)
    await service.mark_read_by_customer(session, conversation, body.seq)
    return Response(status_code=204)


@router.put("/conversations/{conversation_id}/block", status_code=204)
async def customer_block(
    conversation_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> Response:
    ref = await _who(session, quotes_ctx, principal, guest)
    conversation = await service.get_for_customer(session, ref, conversation_id)
    user_id = principal.user_id if principal else None
    await service.block(session, conversation, side="customer", user_id=user_id)
    return Response(status_code=204)


@router.delete("/conversations/{conversation_id}/block", status_code=204)
async def customer_unblock(
    conversation_id: UUID,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> Response:
    ref = await _who(session, quotes_ctx, principal, guest)
    conversation = await service.get_for_customer(session, ref, conversation_id)
    await service.unblock(session, conversation, side="customer", now=utcnow())
    return Response(status_code=204)


@router.post(
    "/conversations/{conversation_id}/messages/{message_id}/report",
    status_code=201,
    response_model=MessageReportOut,
)
async def customer_report(
    conversation_id: UUID,
    message_id: UUID,
    body: MessageReportIn,
    session: DbSession,
    quotes_ctx: QuotesCtx,
    principal: OptionalPrincipal,
    guest: GuestHeader = None,
) -> MessageReportOut:
    ref = await _who(session, quotes_ctx, principal, guest)
    conversation = await service.get_for_customer(session, ref, conversation_id)
    message = await service.message_in(session, conversation, message_id)
    if message.sender_kind == "customer":
        raise AppError("report.own_message", status=422, title="This is your own message")
    await reviews.report_message(
        session,
        message_id=message_id,
        business_id=conversation.business_id,
        reporter_user_id=None,
        reporter_ref=ref,
        reason=body.reason,
        note=body.note,
    )
    await service.flag_reported(session, conversation, utcnow())
    return MessageReportOut()


# --- shop -------------------------------------------------------------------------------------

SHOP = "/businesses/{business_id}/conversations"


@router.post(SHOP, response_model=ConversationOut, summary="Open the chat about a request")
async def shop_start(
    body: ShopConversationStartIn, p: Members, session: DbSession, lang: LangQ = "rw"
) -> ConversationOut:
    request, facts, _ = await chat.thread_facts(session, body.request_id, p.business_id)
    conversation = await service.find_pair(session, body.request_id, p.business_id)
    if conversation is None:
        reason = service.closed_reason("shop", facts, utcnow())
        if reason is not None:
            raise AppError(
                "conversation.closed",
                status=409,
                title="This chat is closed",
                extra={"reason": reason},
            )
        conversation = await service.open_thread(
            session,
            request_id=body.request_id,
            business_id=p.business_id,
            customer_ref=request.customer_ref,
            lang=request.lang,
        )
    unread = await service.member_unread(session, p.business_id, p.user_id, [conversation.id])
    return await _one(
        session, conversation, side="shop", unread=unread.get(conversation.id, 0), lang=lang
    )


@router.get(SHOP, response_model=ConversationPage, summary="Shop inbox")
async def shop_threads(
    p: Members,
    session: DbSession,
    request_id: UUID | None = None,
    needs_reply: bool = False,
    cursor: str | None = None,
    limit: Limit = 20,
    lang: LangQ = "rw",
) -> ConversationPage:
    rows = await service.threads(
        session,
        business_id=p.business_id,
        request_id=request_id,
        needs_reply=needs_reply,
        before=_before(cursor),
        limit=limit + 1,
    )
    unread = await service.member_unread(session, p.business_id, p.user_id)
    return ConversationPage(
        items=await chat.views(session, rows[:limit], side="shop", unread=unread, lang=lang),
        next_cursor=_page_cursor(rows, limit),
        unread_total=sum(unread.values()),
    )


@router.get(SHOP + "/unread", response_model=UnreadOut)
async def shop_unread(p: Members, session: DbSession) -> UnreadOut:
    unread = await service.member_unread(session, p.business_id, p.user_id)
    return UnreadOut(unread=sum(unread.values()), threads=len(unread))


@router.get(SHOP + "/quick-replies", response_model=QuickRepliesOut)
async def shop_quick_replies(p: Members, session: DbSession, lang: LangQ = "rw") -> QuickRepliesOut:
    return _quick_replies("shop", lang, await service.saved_replies(session, p.business_id))


@router.post(SHOP + "/saved-replies", status_code=201, response_model=SavedReplyOut)
async def add_saved_reply(body: SavedReplyIn, p: Members, session: DbSession) -> SavedReplyOut:
    row = await service.add_saved_reply(session, p.business_id, body.body)
    return SavedReplyOut(id=row.id, body=row.body)


@router.delete(SHOP + "/saved-replies/{reply_id}", status_code=204)
async def delete_saved_reply(reply_id: UUID, p: Members, session: DbSession) -> Response:
    await service.delete_saved_reply(session, p.business_id, reply_id)
    return Response(status_code=204)


@router.get(SHOP + "/{conversation_id}", response_model=ConversationOut)
async def shop_thread(
    conversation_id: UUID, p: Members, session: DbSession, lang: LangQ = "rw"
) -> ConversationOut:
    conversation = await service.get_for_shop(session, p.business_id, conversation_id)
    unread = await service.member_unread(session, p.business_id, p.user_id, [conversation_id])
    return await _one(
        session, conversation, side="shop", unread=unread.get(conversation_id, 0), lang=lang
    )


@router.get(SHOP + "/{conversation_id}/messages", response_model=MessagePage)
async def shop_messages(
    conversation_id: UUID,
    p: Members,
    session: DbSession,
    media_ctx: MediaCtx,
    cursor: str | None = None,
    after_seq: Annotated[int | None, Query(ge=0)] = None,
    limit: Limit = 30,
) -> MessagePage:
    await service.get_for_shop(session, p.business_id, conversation_id)
    return await _message_page(
        session,
        media_ctx,
        conversation_id,
        side="shop",
        cursor=cursor,
        after_seq=after_seq,
        limit=limit,
    )


@router.post(SHOP + "/{conversation_id}/messages", status_code=201, response_model=MessageOut)
async def shop_send(
    conversation_id: UUID,
    body: MessageIn,
    p: Members,
    request: Request,
    session: DbSession,
    media_ctx: MediaCtx,
    idempotency_key: IdemHeader,
) -> JSONResponse:
    conversation = await service.get_for_shop(session, p.business_id, conversation_id)
    return await _send(
        session,
        media_ctx,
        request,
        conversation,
        sender=service.Sender("shop", f"u:{p.user_id}", p.user_id),
        body=body,
        key=idempotency_key,
        principal=f"b:{p.business_id}:{p.user_id}",
        owner=(p.user_id, None),
    )


@router.post(SHOP + "/{conversation_id}/read", status_code=204)
async def shop_read(
    conversation_id: UUID, body: ReadIn, p: Members, session: DbSession
) -> Response:
    conversation = await service.get_for_shop(session, p.business_id, conversation_id)
    await service.mark_read_by_member(session, conversation, p.user_id, body.seq)
    return Response(status_code=204)


@router.put(SHOP + "/{conversation_id}/block", status_code=204)
async def shop_block(conversation_id: UUID, p: Members, session: DbSession) -> Response:
    conversation = await service.get_for_shop(session, p.business_id, conversation_id)
    await service.block(session, conversation, side="shop", user_id=p.user_id)
    return Response(status_code=204)


@router.delete(SHOP + "/{conversation_id}/block", status_code=204)
async def shop_unblock(conversation_id: UUID, p: Members, session: DbSession) -> Response:
    conversation = await service.get_for_shop(session, p.business_id, conversation_id)
    await service.unblock(session, conversation, side="shop", now=utcnow())
    return Response(status_code=204)


@router.post(
    SHOP + "/{conversation_id}/messages/{message_id}/report",
    status_code=201,
    response_model=MessageReportOut,
)
async def shop_report(
    conversation_id: UUID,
    message_id: UUID,
    body: MessageReportIn,
    p: Members,
    session: DbSession,
) -> MessageReportOut:
    conversation = await service.get_for_shop(session, p.business_id, conversation_id)
    message = await service.message_in(session, conversation, message_id)
    if message.sender_kind == "shop":
        raise AppError("report.own_message", status=422, title="Your shop wrote this message")
    await reviews.report_message(
        session,
        message_id=message_id,
        business_id=p.business_id,
        reporter_user_id=p.user_id,
        reporter_ref=None,
        reason=body.reason,
        note=body.note,
    )
    await service.flag_reported(session, conversation, utcnow())
    return MessageReportOut()


# --- moderation -------------------------------------------------------------------------------


@router.get(
    "/admin/message-reports/{report_id}/conversation",
    response_model=ModerationThreadOut,
    tags=["admin"],
    summary="Read a reported chat (audited)",
)
async def reported_thread(
    report_id: UUID, staff: Moderators, session: DbSession, media_ctx: MediaCtx
) -> ModerationThreadOut:
    report = await reviews.get_report(session, report_id)
    if report.subject_type != "message":
        raise NotFound("conversation.not_found")
    message = await service.message(session, report.subject_id)
    # RLS shows staff only threads with an open report: a handled one is closed to them again.
    conversation = None if message is None else await service.get(session, message.conversation_id)
    if message is None or conversation is None:
        raise NotFound("conversation.not_found")
    rows = await service.messages(session, conversation.id, limit=100)
    rows.reverse()
    flagged = await reviews.open_message_reports(session, [m.id for m in rows])
    shown = await chat.message_views(session, media_ctx, rows, side="shop")
    async with system_context(session):
        shop = await businesses.get_business(session, conversation.business_id)
    await audit.record(
        session,
        action="conversation.moderation_view",
        entity_type="conversation",
        entity_id=conversation.id,
        actor_user_id=staff.user_id,
        actor_type="admin",
        meta={"report_id": str(report_id)},
    )
    return ModerationThreadOut(
        conversation_id=conversation.id,
        business_id=conversation.business_id,
        shop_name=shop.name,
        messages=[
            ModerationMessageOut(
                id=m.id,
                seq=m.seq,
                sender=m.sender_kind,
                body=m.body,
                photos=view.photos,
                hidden=m.hidden_at is not None,
                reported=m.id in flagged,
                created_at=m.created_at,
            )
            for m, view in zip(rows, shown, strict=True)
        ],
    )


@router.get(
    "/admin/message-reports",
    response_model=MessageReportPage,
    tags=["admin"],
    summary="Reported chat messages",
)
async def message_report_queue(
    _: Moderators,
    session: DbSession,
    status: Annotated[str, Query(pattern="^(open|actioned|dismissed)$")] = "open",
    cursor: str | None = None,
    limit: Limit = 20,
) -> MessageReportPage:
    decoded = decode_cursor(cursor)
    try:
        before = UUID(decoded["id"]) if decoded else None
    except (KeyError, ValueError, TypeError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc
    rows = await reviews.report_queue(
        session,
        status=status,
        before=before,
        limit=limit + 1,
        subjects=reviews.MESSAGE_SUBJECTS,
    )
    page = rows[:limit]
    return MessageReportPage(
        items=[_report_item(r) for r in page],
        next_cursor=encode_cursor({"id": str(page[-1].id)}) if len(rows) > limit and page else None,
        open_count=await reviews.open_reports(session, reviews.MESSAGE_SUBJECTS),
    )


def _report_item(r: Any) -> MessageReportItemOut:
    return MessageReportItemOut(
        id=r.id,
        message_id=r.subject_id,
        business_id=r.subject_business_id,
        reason=r.reason,
        note=r.note,
        status=r.status,
        outcome=r.outcome,
        created_at=r.created_at,
        handled_at=r.handled_at,
    )


@router.post(
    "/admin/message-reports/{report_id}/resolve",
    response_model=MessageReportItemOut,
    tags=["admin"],
)
async def resolve_message_report(
    report_id: UUID, body: MessageResolveIn, staff: Moderators, session: DbSession
) -> MessageReportItemOut:
    pending = await reviews.get_report(session, report_id)
    if pending.subject_type != "message":
        raise NotFound("report.not_found")
    if body.action == "hide_message" and pending.status == "open":
        known = ("abuse", "personal_data", "spam", "scam")
        await service.hide(
            session,
            pending.subject_id,
            reason=pending.reason if pending.reason in known else "other",
            now=utcnow(),
        )
    row = await reviews.resolve_report(
        session,
        report_id=report_id,
        staff_user_id=staff.user_id,
        action=body.action,
        hide_reason=None,
        now=utcnow(),
    )
    await _close_to_staff(session, row.subject_id)
    return _report_item(row)


async def _close_to_staff(session: AsyncSession, message_id: UUID) -> None:
    """Once no report about a thread is open, staff can no longer read it."""
    async with system_context(session):
        message = await service.message(session, message_id)
        if message is None:
            return
        ids = await service.message_ids(session, message.conversation_id)
    if not await reviews.open_message_reports(session, ids):
        await service.clear_reported(session, message.conversation_id)
