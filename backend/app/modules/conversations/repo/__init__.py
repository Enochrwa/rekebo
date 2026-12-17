"""Queries over the conversation tables only."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, delete, func, or_, select, text, tuple_, update
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.uuid7 import uuid7
from app.modules.conversations.models import (
    Conversation,
    ConversationBlock,
    ConversationMessage,
    ConversationRead,
    InboundMessage,
    SavedReply,
)

M = ConversationMessage
C = Conversation


async def get(session: AsyncSession, conversation_id: UUID) -> Conversation | None:
    return await session.get(C, conversation_id, populate_existing=True)


async def by_pair(
    session: AsyncSession, request_id: UUID, business_id: UUID
) -> Conversation | None:
    return await session.scalar(
        select(C).where(C.request_id == request_id, C.business_id == business_id)
    )


async def by_code(session: AsyncSession, code: str) -> Conversation | None:
    return await session.scalar(select(C).where(C.code == code))


async def lock(session: AsyncSession, conversation_id: UUID) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"conversation:{conversation_id}"},
    )


async def lock_sender(session: AsyncSession, sender_key: str) -> None:
    """Rate limits count rows: serialise one sender so parallel requests cannot all pass."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"sender:{sender_key}"},
    )


async def page(
    session: AsyncSession,
    *,
    business_id: UUID | None,
    customer_ref: str | None,
    request_id: UUID | None,
    needs_reply: bool,
    before: tuple[datetime, UUID] | None,
    limit: int,
) -> list[Conversation]:
    query = select(C).where(C.last_seq > 0)
    if business_id is not None:
        query = query.where(C.business_id == business_id)
    if customer_ref is not None:
        query = query.where(C.customer_ref == customer_ref)
    if request_id is not None:
        query = query.where(C.request_id == request_id)
    if needs_reply:
        query = query.where(C.last_sender == "customer")
    if before is not None:
        query = query.where(tuple_(C.last_message_at, C.id) < before)
    query = query.order_by(C.last_message_at.desc(), C.id.desc()).limit(limit)
    return list((await session.scalars(query)).all())


async def messages(
    session: AsyncSession,
    conversation_id: UUID,
    *,
    before_seq: int | None,
    after_seq: int | None,
    limit: int,
) -> list[ConversationMessage]:
    """Newest first, except when polling (`after_seq`): then oldest first."""
    query = select(M).where(M.conversation_id == conversation_id)
    if after_seq is not None:
        query = query.where(M.seq > after_seq).order_by(M.seq)
    else:
        if before_seq is not None:
            query = query.where(M.seq < before_seq)
        query = query.order_by(M.seq.desc())
    return list((await session.scalars(query.limit(limit))).all())


async def latest(session: AsyncSession, conversation_ids: list[UUID]) -> dict[UUID, M]:
    if not conversation_ids:
        return {}
    rows = await session.scalars(
        select(M)
        .ext(distinct_on(M.conversation_id))
        .where(M.conversation_id.in_(conversation_ids))
        .order_by(M.conversation_id, M.seq.desc())
    )
    return {m.conversation_id: m for m in rows}


async def message(session: AsyncSession, message_id: UUID) -> ConversationMessage | None:
    return await session.get(M, message_id, populate_existing=True)


async def count_since(
    session: AsyncSession, sender_key: str, since: datetime, conversation_id: UUID | None = None
) -> int:
    query = (
        select(func.count()).select_from(M).where(M.sender_key == sender_key, M.created_at > since)
    )
    if conversation_id is not None:
        query = query.where(M.conversation_id == conversation_id)
    return int(await session.scalar(query) or 0)


async def unanswered(session: AsyncSession, conversation_id: UUID, side: str) -> int:
    """Messages `side` wrote since the other side last wrote."""
    other = (
        select(func.coalesce(func.max(M.seq), 0))
        .where(M.conversation_id == conversation_id, M.sender_kind != side)
        .scalar_subquery()
    )
    return int(
        await session.scalar(
            select(func.count())
            .select_from(M)
            .where(M.conversation_id == conversation_id, M.sender_kind == side, M.seq > other)
        )
        or 0
    )


async def customer_unread(
    session: AsyncSession, customer_ref: str, conversation_ids: list[UUID] | None = None
) -> dict[UUID, int]:
    query = (
        select(M.conversation_id, func.count())
        .join(C, C.id == M.conversation_id)
        .where(
            C.customer_ref == customer_ref,
            M.sender_kind == "shop",
            M.seq > C.customer_read_seq,
            M.hidden_at.is_(None),
        )
        .group_by(M.conversation_id)
    )
    if conversation_ids is not None:
        query = query.where(M.conversation_id.in_(conversation_ids))
    return {row[0]: row[1] for row in (await session.execute(query)).all()}


async def member_unread(
    session: AsyncSession,
    business_id: UUID,
    user_id: UUID,
    conversation_ids: list[UUID] | None = None,
) -> dict[UUID, int]:
    read = func.coalesce(ConversationRead.last_read_seq, 0)
    query = (
        select(M.conversation_id, func.count())
        .join(C, C.id == M.conversation_id)
        .outerjoin(
            ConversationRead,
            and_(ConversationRead.conversation_id == C.id, ConversationRead.user_id == user_id),
        )
        .where(
            C.business_id == business_id,
            M.sender_kind == "customer",
            # A colleague's answer settles everything before it.
            M.seq > func.greatest(read, C.shop_replied_seq),
            M.hidden_at.is_(None),
        )
        .group_by(M.conversation_id)
    )
    if conversation_ids is not None:
        query = query.where(M.conversation_id.in_(conversation_ids))
    return {row[0]: row[1] for row in (await session.execute(query)).all()}


async def member_read_seq(session: AsyncSession, conversation_id: UUID, user_id: UUID) -> int:
    return int(
        await session.scalar(
            select(ConversationRead.last_read_seq).where(
                ConversationRead.conversation_id == conversation_id,
                ConversationRead.user_id == user_id,
            )
        )
        or 0
    )


async def set_member_read(
    session: AsyncSession, *, conversation_id: UUID, business_id: UUID, user_id: UUID, seq: int
) -> None:
    stmt = insert(ConversationRead).values(
        id=uuid7(),
        conversation_id=conversation_id,
        business_id=business_id,
        user_id=user_id,
        last_read_seq=seq,
    )
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=["conversation_id", "user_id"],
            set_={
                "last_read_seq": func.greatest(ConversationRead.last_read_seq, seq),
                "updated_at": func.now(),
            },
        )
    )


async def senders(session: AsyncSession, conversation_id: UUID, side: str) -> list[UUID]:
    rows = await session.scalars(
        select(M.sender_user_id)
        .where(
            M.conversation_id == conversation_id,
            M.sender_kind == side,
            M.sender_user_id.is_not(None),
        )
        .distinct()
    )
    return [r for r in rows if r is not None]


# --- blocks ---------------------------------------------------------------------------------------


async def active_blocks(
    session: AsyncSession, business_id: UUID, customer_ref: str
) -> list[ConversationBlock]:
    return list(
        (
            await session.scalars(
                select(ConversationBlock).where(
                    ConversationBlock.business_id == business_id,
                    ConversationBlock.customer_ref == customer_ref,
                    ConversationBlock.lifted_at.is_(None),
                )
            )
        ).all()
    )


# --- saved replies --------------------------------------------------------------------------------


async def saved_replies(session: AsyncSession, business_id: UUID) -> list[SavedReply]:
    return list(
        (
            await session.scalars(
                select(SavedReply)
                .where(SavedReply.business_id == business_id)
                .order_by(SavedReply.created_at, SavedReply.id)
            )
        ).all()
    )


async def delete_saved_reply(session: AsyncSession, business_id: UUID, reply_id: UUID) -> int:
    result = await session.execute(
        delete(SavedReply).where(SavedReply.id == reply_id, SavedReply.business_id == business_id)
    )
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


# --- inbound --------------------------------------------------------------------------------------


async def claim_inbound(
    session: AsyncSession,
    *,
    provider: str,
    provider_msg_id: str,
    phone_hash: bytes,
    now: datetime,
) -> UUID | None:
    stmt = (
        insert(InboundMessage)
        .values(
            id=uuid7(),
            provider=provider,
            provider_msg_id=provider_msg_id,
            phone_hash=phone_hash,
            received_at=now,
        )
        .on_conflict_do_nothing(index_elements=["provider", "provider_msg_id"])
        .returning(InboundMessage.id)
    )
    return await session.scalar(stmt)


async def set_outcome(session: AsyncSession, inbound_id: UUID, outcome: str) -> None:
    await session.execute(
        update(InboundMessage).where(InboundMessage.id == inbound_id).values(outcome=outcome)
    )


async def hinted_since(session: AsyncSession, phone_hash: bytes, since: datetime) -> int:
    return int(
        await session.scalar(
            select(func.count())
            .select_from(InboundMessage)
            .where(
                InboundMessage.phone_hash == phone_hash,
                InboundMessage.received_at > since,
                InboundMessage.outcome.like("hint:%"),
            )
        )
        or 0
    )


async def purge_inbound(session: AsyncSession, before: datetime) -> None:
    await session.execute(delete(InboundMessage).where(InboundMessage.received_at < before))


# --- retention ------------------------------------------------------------------------------------


async def due_for_redaction(
    session: AsyncSession, before: datetime, limit: int
) -> list[ConversationMessage]:
    query = (
        select(M)
        .join(C, C.id == M.conversation_id)
        .where(
            M.redacted_at.is_(None),
            C.last_message_at < before,
            C.reported_at.is_(None),  # legal hold while a report is open
            or_(M.body.is_not(None), func.cardinality(M.photo_media_ids) > 0),
        )
        .limit(limit)
    )
    return list((await session.scalars(query)).all())


async def claim(session: AsyncSession, *, guest_ref: str, user_ref: str) -> None:
    await session.execute(
        update(C).where(C.customer_ref == guest_ref).values(customer_ref=user_ref)
    )
    taken = select(ConversationBlock.business_id, ConversationBlock.blocked_by).where(
        ConversationBlock.customer_ref == user_ref, ConversationBlock.lifted_at.is_(None)
    )
    await session.execute(
        update(ConversationBlock)
        .where(
            ConversationBlock.customer_ref == guest_ref,
            tuple_(ConversationBlock.business_id, ConversationBlock.blocked_by).not_in(taken),
        )
        .values(customer_ref=user_ref)
    )


async def message_ids(session: AsyncSession, conversation_id: UUID) -> list[UUID]:
    return list(
        (await session.scalars(select(M.id).where(M.conversation_id == conversation_id))).all()
    )
