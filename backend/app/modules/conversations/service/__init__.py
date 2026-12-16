"""Conversations public facade (Sprint 6B, ADR-0024).

Callers set the RLS context (`set_customer_ref`, business context, or `system_context` for the
channel bridge) and pass in the facts other modules own: whether the thread is still open
(`closed`) and which side the caller is. This module never calls a provider and never puts a
message body anywhere but its own table."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, Conflict, Forbidden, NotFound, TooManyRequests
from app.core.public_code import new_public_code
from app.db.locks import lock_request
from app.db.outbox import enqueue
from app.db.rls import system_context
from app.db.uuid7 import uuid7
from app.modules.conversations import repo
from app.modules.conversations.models import (
    Conversation,
    ConversationBlock,
    ConversationMessage,
    SavedReply,
)
from app.modules.conversations.service.pure import (
    QUICK_REPLIES,
    ThreadFacts,
    clean_body,
    closed_reason,
    hint,
    quick_reply_body,
    split_code,
)

MESSAGE_SENT = "conversation.message_sent"
SAVED_REPLY_LIMIT = 10
INBOUND_KEPT = timedelta(days=30)


@dataclass(frozen=True)
class Sender:
    side: str  # "customer" | "shop"
    key: str  # rate-limit identity: the customer ref or "u:<user id>"
    user_id: UUID | None = None


@dataclass(frozen=True)
class Draft:
    body: str | None = None
    quick_reply: str | None = None
    photo_media_ids: tuple[UUID, ...] = ()
    via: str = "app"
    provider_msg_id: str | None = None


# --- threads --------------------------------------------------------------------------------------


async def open_thread(
    session: AsyncSession,
    *,
    request_id: UUID,
    business_id: UUID,
    customer_ref: str,
    lang: str,
) -> Conversation:
    """Get or create the one thread between this customer's request and this shop. The caller
    has already proven that the shop is a recipient of the request."""
    await lock_request(session, request_id)
    found = await repo.by_pair(session, request_id, business_id)
    if found is not None:
        return found
    conversation = Conversation(
        id=uuid7(),
        business_id=business_id,
        request_id=request_id,
        customer_ref=customer_ref,
        code=new_public_code(),
        lang=lang,
        last_seq=0,
        customer_read_seq=0,
        shop_replied_seq=0,
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def get_for_customer(
    session: AsyncSession, customer_ref: str, conversation_id: UUID
) -> Conversation:
    conversation = await repo.get(session, conversation_id)
    if conversation is None or conversation.customer_ref != customer_ref:
        raise NotFound("conversation.not_found")
    return conversation


async def get_for_shop(
    session: AsyncSession, business_id: UUID, conversation_id: UUID
) -> Conversation:
    conversation = await repo.get(session, conversation_id)
    if conversation is None or conversation.business_id != business_id:
        raise NotFound("conversation.not_found")
    return conversation


async def get(session: AsyncSession, conversation_id: UUID) -> Conversation | None:
    """Under the caller's RLS context (workers and the bridge use `system_context`)."""
    return await repo.get(session, conversation_id)


async def find_by_code(session: AsyncSession, code: str) -> Conversation | None:
    return await repo.by_code(session, code)


async def find_pair(
    session: AsyncSession, request_id: UUID, business_id: UUID
) -> Conversation | None:
    return await repo.by_pair(session, request_id, business_id)


async def threads(
    session: AsyncSession,
    *,
    business_id: UUID | None = None,
    customer_ref: str | None = None,
    request_id: UUID | None = None,
    needs_reply: bool = False,
    before: tuple[datetime, UUID] | None = None,
    limit: int = 20,
) -> list[Conversation]:
    if business_id is None and customer_ref is None:
        raise ValueError("a listing belongs to a shop or a customer")
    return await repo.page(
        session,
        business_id=business_id,
        customer_ref=customer_ref,
        request_id=request_id,
        needs_reply=needs_reply,
        before=before,
        limit=limit,
    )


async def claim_guest_threads(session: AsyncSession, *, guest_ref: str, user_ref: str) -> None:
    """A guest signed in: their threads and blocks follow them."""
    async with system_context(session):
        await repo.claim(session, guest_ref=guest_ref, user_ref=user_ref)


# --- blocks ---------------------------------------------------------------------------------------


async def blocked_by(session: AsyncSession, conversation: Conversation) -> set[str]:
    rows = await repo.active_blocks(session, conversation.business_id, conversation.customer_ref)
    return {row.blocked_by for row in rows}


async def block(
    session: AsyncSession, conversation: Conversation, *, side: str, user_id: UUID | None
) -> None:
    if side in await blocked_by(session, conversation):
        return
    session.add(
        ConversationBlock(
            id=uuid7(),
            business_id=conversation.business_id,
            customer_ref=conversation.customer_ref,
            blocked_by=side,
            created_by_user_id=user_id,
        )
    )
    await session.flush()


async def unblock(
    session: AsyncSession, conversation: Conversation, *, side: str, now: datetime
) -> None:
    for row in await repo.active_blocks(
        session, conversation.business_id, conversation.customer_ref
    ):
        if row.blocked_by == side:
            row.lifted_at = now
    await session.flush()


# --- messages -------------------------------------------------------------------------------------


async def _check_limits(
    session: AsyncSession,
    settings: Settings,
    conversation: Conversation,
    sender: Sender,
    now: datetime,
) -> None:
    await repo.lock_sender(session, sender.key)
    window = timedelta(minutes=10)
    recent = await repo.count_since(session, sender.key, now - window, conversation.id)
    if recent >= settings.message_thread_limit:
        raise TooManyRequests("conversation.slow_down", retry_after=int(window.total_seconds()))
    today = await repo.count_since(session, sender.key, now - timedelta(days=1))
    if today >= settings.message_daily_limit:
        raise TooManyRequests("conversation.daily_limit", retry_after=3600)
    if sender.side == "customer":
        waiting = await repo.unanswered(session, conversation.id, "customer")
        if waiting >= settings.message_unanswered_limit:
            raise TooManyRequests("conversation.wait_for_reply", retry_after=3600)


async def send(
    session: AsyncSession,
    settings: Settings,
    conversation: Conversation,
    *,
    sender: Sender,
    draft: Draft,
    closed: str | None,
    now: datetime,
) -> ConversationMessage:
    await repo.lock(session, conversation.id)
    await session.refresh(conversation)
    if closed is not None:
        raise AppError(
            "conversation.closed",
            status=409,
            title="This chat is closed",
            extra={"reason": closed},
        )
    blocks = await blocked_by(session, conversation)
    if sender.side in blocks:
        raise Conflict("conversation.you_blocked")
    if blocks:
        raise Forbidden("conversation.closed_to_you")

    body = clean_body(draft.body)
    if draft.quick_reply is not None:
        body = quick_reply_body(sender.side, draft.quick_reply, conversation.lang)
        if body is None:
            raise AppError("conversation.quick_reply_unknown", status=422, title="Unknown reply")
    if body is None and not draft.photo_media_ids:
        raise AppError("conversation.empty", status=422, title="Nothing to send")
    await _check_limits(session, settings, conversation, sender, now)

    seq = conversation.last_seq + 1
    message = ConversationMessage(
        id=uuid7(),
        conversation_id=conversation.id,
        business_id=conversation.business_id,
        seq=seq,
        sender_kind=sender.side,
        sender_user_id=sender.user_id,
        sender_key=sender.key,
        body=body,
        quick_reply=draft.quick_reply,
        via=draft.via,
        provider_msg_id=draft.provider_msg_id,
        photo_media_ids=list(draft.photo_media_ids),
        created_at=now,
    )
    session.add(message)
    await session.flush()
    conversation.last_seq = seq
    conversation.last_sender = sender.side
    conversation.last_message_at = now
    conversation.updated_at = now
    # Writing means having read what came before.
    if sender.side == "customer":
        conversation.customer_read_seq = seq
    else:
        conversation.shop_replied_seq = seq
    await session.flush()
    await enqueue(
        session,
        MESSAGE_SENT,
        {"conversation_id": str(conversation.id), "message_id": str(message.id)},
    )
    return message


async def messages(
    session: AsyncSession,
    conversation_id: UUID,
    *,
    before_seq: int | None = None,
    after_seq: int | None = None,
    limit: int = 30,
) -> list[ConversationMessage]:
    return await repo.messages(
        session, conversation_id, before_seq=before_seq, after_seq=after_seq, limit=limit
    )


async def latest_messages(
    session: AsyncSession, conversation_ids: list[UUID]
) -> dict[UUID, ConversationMessage]:
    return await repo.latest(session, conversation_ids)


async def message(session: AsyncSession, message_id: UUID) -> ConversationMessage | None:
    return await repo.message(session, message_id)


async def message_in(
    session: AsyncSession, conversation: Conversation, message_id: UUID
) -> ConversationMessage:
    found = await repo.message(session, message_id)
    if found is None or found.conversation_id != conversation.id:
        raise NotFound("conversation.message_not_found")
    return found


# --- read state -----------------------------------------------------------------------------------


async def mark_read_by_customer(
    session: AsyncSession, conversation: Conversation, seq: int
) -> None:
    seq = min(seq, conversation.last_seq)
    if seq > conversation.customer_read_seq:
        conversation.customer_read_seq = seq
        await session.flush()


async def mark_read_by_member(
    session: AsyncSession, conversation: Conversation, user_id: UUID, seq: int
) -> None:
    await repo.set_member_read(
        session,
        conversation_id=conversation.id,
        business_id=conversation.business_id,
        user_id=user_id,
        seq=min(seq, conversation.last_seq),
    )


async def member_read_seq(session: AsyncSession, conversation: Conversation, user_id: UUID) -> int:
    """How far this member is up to date (a colleague's answer counts)."""
    own = await repo.member_read_seq(session, conversation.id, user_id)
    return max(own, conversation.shop_replied_seq)


async def customer_unread(
    session: AsyncSession, customer_ref: str, ids: list[UUID] | None = None
) -> dict[UUID, int]:
    return await repo.customer_unread(session, customer_ref, ids)


async def member_unread(
    session: AsyncSession, business_id: UUID, user_id: UUID, ids: list[UUID] | None = None
) -> dict[UUID, int]:
    return await repo.member_unread(session, business_id, user_id, ids)


async def shop_senders(session: AsyncSession, conversation_id: UUID) -> list[UUID]:
    return await repo.senders(session, conversation_id, "shop")


# --- moderation and retention ---------------------------------------------------------------------


async def flag_reported(session: AsyncSession, conversation: Conversation, now: datetime) -> None:
    """Opens the thread to platform staff until every report about it is handled."""
    if conversation.reported_at is None:
        conversation.reported_at = now
        await session.flush()


async def clear_reported(session: AsyncSession, conversation_id: UUID) -> None:
    async with system_context(session):
        conversation = await repo.get(session, conversation_id)
        if conversation is not None:
            conversation.reported_at = None
            await session.flush()


async def message_ids(session: AsyncSession, conversation_id: UUID) -> list[UUID]:
    return await repo.message_ids(session, conversation_id)


async def hide(
    session: AsyncSession, message_id: UUID, *, reason: str, now: datetime
) -> ConversationMessage:
    """Moderators hide; the row stays (the other side sees that something was removed)."""
    async with system_context(session):
        found = await repo.message(session, message_id)
        if found is None:
            raise NotFound("conversation.message_not_found")
        if found.hidden_at is None:
            found.hidden_at, found.hidden_reason = now, reason
            await session.flush()
    return found


async def redact_old(session: AsyncSession, *, retention_days: int, now: datetime) -> list[UUID]:
    """Erase words and photo links from long-idle threads. Returns the detached photo ids so the
    caller can delete the files. Requires no context: it sets the system one."""
    async with system_context(session):
        due = await repo.due_for_redaction(session, now - timedelta(days=retention_days), 500)
        photos: list[UUID] = []
        for row in due:
            photos.extend(row.photo_media_ids)
            row.body, row.photo_media_ids, row.redacted_at = None, [], now
        await repo.purge_inbound(session, now - INBOUND_KEPT)
        await session.flush()
    return photos


# --- saved replies --------------------------------------------------------------------------------


async def saved_replies(session: AsyncSession, business_id: UUID) -> list[SavedReply]:
    return await repo.saved_replies(session, business_id)


async def add_saved_reply(session: AsyncSession, business_id: UUID, body: str) -> SavedReply:
    await repo.lock_sender(session, f"saved:{business_id}")
    cleaned = clean_body(body)
    if cleaned is None or len(cleaned) < 2:
        raise AppError("conversation.empty", status=422, title="Nothing to save")
    if len(await repo.saved_replies(session, business_id)) >= SAVED_REPLY_LIMIT:
        raise Conflict("conversation.saved_replies_full")
    row = SavedReply(id=uuid7(), business_id=business_id, body=cleaned)
    session.add(row)
    await session.flush()
    return row


async def delete_saved_reply(session: AsyncSession, business_id: UUID, reply_id: UUID) -> None:
    if not await repo.delete_saved_reply(session, business_id, reply_id):
        raise NotFound("conversation.saved_reply_not_found")


# --- inbound --------------------------------------------------------------------------------------


async def claim_inbound(
    session: AsyncSession, *, provider: str, provider_msg_id: str, phone_hash: bytes, now: datetime
) -> UUID | None:
    """None when this provider message was already processed."""
    return await repo.claim_inbound(
        session,
        provider=provider,
        provider_msg_id=provider_msg_id,
        phone_hash=phone_hash,
        now=now,
    )


async def inbound_outcome(session: AsyncSession, inbound_id: UUID, outcome: str) -> None:
    await repo.set_outcome(session, inbound_id, outcome[:20])


async def may_hint(session: AsyncSession, phone_hash: bytes, now: datetime) -> bool:
    """Never more than three automatic answers a day to one number."""
    return await repo.hinted_since(session, phone_hash, now - timedelta(days=1)) < 3


__all__ = [
    "MESSAGE_SENT",
    "QUICK_REPLIES",
    "Draft",
    "Sender",
    "ThreadFacts",
    "add_saved_reply",
    "block",
    "blocked_by",
    "claim_guest_threads",
    "claim_inbound",
    "clean_body",
    "clear_reported",
    "closed_reason",
    "customer_unread",
    "delete_saved_reply",
    "find_by_code",
    "find_pair",
    "flag_reported",
    "get",
    "get_for_customer",
    "get_for_shop",
    "hide",
    "hint",
    "inbound_outcome",
    "latest_messages",
    "mark_read_by_customer",
    "mark_read_by_member",
    "may_hint",
    "member_read_seq",
    "member_unread",
    "message",
    "message_ids",
    "message_in",
    "messages",
    "open_thread",
    "quick_reply_body",
    "redact_old",
    "saved_replies",
    "send",
    "shop_senders",
    "split_code",
    "threads",
    "unblock",
]
