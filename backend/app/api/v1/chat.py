"""Shared composition for conversations: the facts other modules own, and rows to JSON.

Used by the HTTP routes and by the WhatsApp/SMS bridge, so both sides of a thread are judged by
the same rules."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.db.rls import system_context
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.conversations import service as conversations
from app.modules.conversations.schemas import ConversationOut, MessageOut, MessagePhotoOut
from app.modules.geo import service as geo
from app.modules.media import service as media
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets

Conversation = Any  # rows are opaque here: the conversations facade owns the models


async def thread_facts(
    session: AsyncSession, request_id: UUID, business_id: UUID
) -> tuple[requests.RequestFacts, conversations.ThreadFacts, UUID | None]:
    """(request, what decides whether each side may write, ticket id). 404 when the shop never
    received the request."""
    async with system_context(session):
        request, recipient = await requests.shop_facts(
            session, business_id=business_id, request_id=request_id
        )
        ticket = await tickets.find_for_request(session, request.customer_ref, request_id)
    if ticket is not None and ticket.business_id != business_id:
        ticket = None
    facts = conversations.ThreadFacts(
        request_status=request.status,
        recipient_status=recipient.status,
        ticket_status=ticket.status if ticket else None,
        ticket_closed_at=(ticket.collected_at or ticket.cancelled_at) if ticket else None,
        warranty_days=ticket.warranty_days if ticket else 0,
    )
    return request, facts, ticket.id if ticket else None


async def closed_for(
    session: AsyncSession, conversation: Conversation, side: str, now: datetime
) -> str | None:
    _, facts, _ = await thread_facts(session, conversation.request_id, conversation.business_id)
    return conversations.closed_reason(side, facts, now)


async def views(
    session: AsyncSession,
    rows: list[Conversation],
    *,
    side: str,
    unread: dict[UUID, int],
    lang: str,
) -> list[ConversationOut]:
    now = utcnow()
    latest = await conversations.latest_messages(session, [c.id for c in rows])
    out: list[ConversationOut] = []
    for c in rows:
        request, facts, ticket_id = await thread_facts(session, c.request_id, c.business_id)
        categories = await catalog.get_categories(session, [request.category_id])
        district = await geo.get_area(session, request.district_id)
        if side == "customer":
            title = (await businesses.get_business(session, c.business_id)).name
        else:
            title = f"#{c.code}"
        blocks = await conversations.blocked_by(session, c)
        reason = conversations.closed_reason(side, facts, now)
        if reason is None and blocks - {side}:
            reason = "blocked"
        last = latest.get(c.id)
        out.append(
            ConversationOut(
                id=c.id,
                code=c.code,
                request_id=c.request_id,
                business_id=c.business_id,
                item=catalog.category_name(categories[0], lang) if categories else "",
                district_name=geo.area_name(district, lang) if district else "",
                title=title,
                last_message=None if last is None or last.hidden_at else last.body,
                last_sender=c.last_sender,
                last_message_at=c.last_message_at,
                unread=unread.get(c.id, 0),
                needs_reply=c.last_sender == "customer",
                can_write=reason is None and side not in blocks,
                closed_reason=reason,
                blocked_by_me=side in blocks,
                ticket_id=ticket_id,
            )
        )
    return out


async def message_views(
    session: AsyncSession, media_ctx: media.MediaContext, rows: list[Any], *, side: str
) -> list[MessageOut]:
    ids = [i for m in rows if m.hidden_at is None for i in m.photo_media_ids]
    assets = {a.id: a for a in await media.assets_by_id(session, ids)}
    urls: dict[UUID, dict[str, str]] = {}
    for asset_id, asset in assets.items():
        variants = await media.signed_variants(media_ctx, asset)
        urls[asset_id] = {name: str(v["url"]) for name, v in variants.items()}
    return [
        MessageOut(
            id=m.id,
            seq=m.seq,
            sender=m.sender_kind,
            mine=m.sender_kind == side,
            body=None if m.hidden_at else m.body,
            quick_reply=None if m.hidden_at else m.quick_reply,
            via=m.via,
            photos=[]
            if m.hidden_at
            else [MessagePhotoOut(id=i, variants=urls[i]) for i in m.photo_media_ids if i in urls],
            hidden=m.hidden_at is not None,
            removed=m.redacted_at is not None,
            created_at=m.created_at,
        )
        for m in rows
    ]
