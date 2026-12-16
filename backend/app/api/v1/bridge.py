"""The channel bridge (C-03): a WhatsApp or SMS reply lands in the right thread.

Rules:
- every provider message is handled once (provider message id);
- the thread comes from the message being quoted, else a `#CODE` the person typed, else the one
  thread we recently wrote to that number about. Two candidates: we ask, we never guess;
- the number must still belong to that side of the thread;
- nothing about the text or the number is logged or stored outside the thread itself."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import chat
from app.core.channels import ChannelMessage, ChannelRegistry
from app.core.config import Settings
from app.core.errors import AppError
from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.conversations import service as conversations
from app.modules.identity import service as identity
from app.modules.notifications import service as notifications
from app.modules.requests import service as requests
from app.workers.chat_alerts import parse_subject

log = structlog.get_logger()


@dataclass(frozen=True)
class Inbound:
    provider: str  # "whatsapp" | "sms"
    message_id: str
    phone: str  # E.164
    text: str | None  # None: a photo, voice note or anything else we do not take
    quoted_id: str | None = None


@dataclass(frozen=True)
class Hint:
    phone: str
    channel: str
    text: str
    lang: str


@dataclass(frozen=True)
class _Target:
    conversation_id: UUID
    sender: conversations.Sender


async def _as_side(
    session: AsyncSession, conversation_id: UUID, side: str, phone: str, user_id: UUID | None
) -> _Target | None:
    """Is this number (still) entitled to speak for `side` of the thread?"""
    conversation = await conversations.get(session, conversation_id)
    if conversation is None:
        return None
    if side == "shop":
        if user_id is None:
            return None
        # A membership row is visible to its own user: say who is asking before looking.
        await set_rls_context(session, user_id=user_id, business_id=conversation.business_id)
        member = await businesses.get_membership(
            session, user_id=user_id, business_id=conversation.business_id
        )
        if member is None:
            return None
        return _Target(conversation.id, conversations.Sender("shop", f"u:{user_id}", user_id))
    request = await requests.load_for_worker(session, conversation.request_id)
    if request is None:
        return None
    owns = request.contact_phone == phone or (
        user_id is not None and conversation.customer_ref == requests.user_ref(user_id)
    )
    if not owns:
        return None
    sender = conversations.Sender("customer", conversation.customer_ref, user_id)
    return _Target(conversation.id, sender)


async def _route(
    session: AsyncSession,
    notify: notifications.NotificationContext,
    inbound: Inbound,
    user_id: UUID | None,
    now: datetime,
) -> tuple[_Target | None, str, str]:
    """(target, text to deliver, why not: "ambiguous" | "unknown" | "")."""
    text = inbound.text or ""
    if inbound.quoted_id:
        subject = await notifications.reply_subject(
            session, notify, provider_ref=inbound.quoted_id, phone=inbound.phone
        )
        parsed = parse_subject(subject) if subject else None
        if parsed:
            target = await _as_side(session, *parsed, inbound.phone, user_id)
            return target, conversations.split_code(text)[1], "" if target else "unknown"

    code, rest = conversations.split_code(text)
    if code:
        found = await conversations.find_by_code(session, code)
        if found is not None:
            for side in ("shop", "customer"):
                target = await _as_side(session, found.id, side, inbound.phone, user_id)
                if target:
                    return target, rest, ""
        return None, rest, "unknown"

    targets: dict[tuple[UUID, str], _Target] = {}
    for subject in await notifications.recent_subjects(
        session, notify, phone=inbound.phone, now=now
    ):
        parsed = parse_subject(subject)
        if parsed and (target := await _as_side(session, *parsed, inbound.phone, user_id)):
            targets[parsed] = target
    if len(targets) == 1:
        return next(iter(targets.values())), text, ""
    return None, text, "ambiguous" if targets else "unknown"


async def receive(
    session: AsyncSession,
    settings: Settings,
    notify: notifications.NotificationContext,
    inbound: Inbound,
    *,
    now: datetime,
) -> Hint | None:
    """Handle one inbound message. Returns an automatic answer to send after commit, if any."""
    if inbound.provider == "whatsapp":
        await notifications.record_inbound(session, notify, phone=inbound.phone, now=now)
    hashed = notifications.phone_hash(notify, inbound.phone)
    async with system_context(session):
        claimed = await conversations.claim_inbound(
            session,
            provider=inbound.provider,
            provider_msg_id=inbound.message_id,
            phone_hash=hashed,
            now=now,
        )
        if claimed is None:
            return None  # a provider retry

        user_id = await identity.user_id_by_phone(session, inbound.phone)
        target, text, problem = await _route(session, notify, inbound, user_id, now)
        lang = "en"
        if target is None:
            outcome, hint = problem, "ambiguous" if problem == "ambiguous" else None
        elif inbound.text is None:
            outcome, hint = "unsupported", "unsupported"
        else:
            conversation = await conversations.get(session, target.conversation_id)
            assert conversation is not None  # _as_side just loaded it
            lang = conversation.lang
            outcome, hint = "delivered", None
            try:
                async with session.begin_nested():
                    await conversations.send(
                        session,
                        settings,
                        conversation,
                        sender=target.sender,
                        draft=conversations.Draft(
                            body=text[:1000],
                            via=inbound.provider,
                            provider_msg_id=f"{inbound.provider}:{inbound.message_id}",
                        ),
                        closed=await chat.closed_for(
                            session, conversation, target.sender.side, now
                        ),
                        now=now,
                    )
            except AppError as exc:
                outcome = "refused"
                hint = "too_fast" if exc.status == 429 else "not_delivered"
                if exc.code == "conversation.empty":
                    hint = None

        answer: Hint | None = None
        if hint and await conversations.may_hint(session, hashed, now):
            answer = Hint(inbound.phone, inbound.provider, conversations.hint(hint, lang), lang)
            outcome = f"hint:{hint}"
        await conversations.inbound_outcome(session, claimed, outcome or "ignored")
    log.info("inbound_message", provider=inbound.provider, outcome=outcome)
    return answer


async def send_hint(channels: ChannelRegistry, settings: Settings, hint: Hint) -> None:
    """Best effort, after the webhook has answered. A hint never carries anyone's words."""
    name = hint.channel
    if not channels.has(name):
        if not (settings.is_dev and channels.has("console")):
            return
        name = "console"
    message = ChannelMessage(hint.phone, "message.hint", {}, hint.lang, text=hint.text)
    result = await channels.get(name).send(message)
    if not result.accepted:
        log.warning("hint_not_sent", channel=name, error_code=result.error_code)
