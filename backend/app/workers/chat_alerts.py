"""A new chat message: tell the other side (C-03).

The words stay in the conversation tables. Outbox payloads and the notification log carry ids
only; the words are read again at send time, and only when relaying is switched on."""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.config import Settings
from app.db.rls import set_rls_context, system_context
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.conversations import service as conversations
from app.modules.identity import service as identity
from app.modules.notifications import service as notifications
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets

# One external message per unread burst, and another one if it is still unread much later.
REMIND_AFTER_SECONDS = 4 * 3600


def subject_for(conversation_id: UUID, side: str) -> str:
    return f"conv:{conversation_id}:{side}"


def parse_subject(subject: str) -> tuple[UUID, str] | None:
    parts = subject.split(":")
    if len(parts) != 3 or parts[0] != "conv" or parts[2] not in ("customer", "shop"):
        return None
    try:
        return UUID(parts[1]), parts[2]
    except ValueError:
        return None


def _bucket(now: datetime) -> int:
    return int(now.timestamp()) // REMIND_AFTER_SECONDS


async def message_sent(
    session: AsyncSession,
    requests_ctx: requests.RequestsContext,
    notify: notifications.NotificationContext,
    *,
    conversation_id: UUID,
    message_id: UUID,
) -> None:
    async with system_context(session):
        conversation = await conversations.get(session, conversation_id)
        message = await conversations.message(session, message_id)
        if conversation is None or message is None or message.hidden_at is not None:
            return
        blocks = await conversations.blocked_by(session, conversation)
    request = await requests.load_for_worker(session, conversation.request_id)
    if request is None:
        return
    web = requests_ctx.settings.web_public_url.rstrip("/")
    relay = requests_ctx.settings.whatsapp_relay_message_text
    now = utcnow()
    shop = await businesses.get_business(session, conversation.business_id)
    context = {"conversation_id": str(conversation.id), "message_id": str(message.id)}

    if message.sender_kind == "shop":
        if "customer" in blocks:
            return
        burst = f"msg:{conversation.id}:c:{conversation.customer_read_seq}:{_bucket(now)}"
        dedupe = f"msg:{message.id}" if relay else burst
        if request.requester_user_id:
            async with system_context(session):
                await notifications.notify_in_app(
                    session,
                    user_id=request.requester_user_id,
                    kind="message.new",
                    params={
                        "conversation_id": str(conversation.id),
                        "request_id": str(request.id),
                        "shop": shop.name,
                    },
                    dedupe_key=burst,
                )
        if request.contact_phone:
            token = requests.track_token(requests_ctx, request)
            await notifications.queue(
                session,
                notify,
                recipient=notifications.Recipient(
                    request.contact_phone, conversation.lang, request.requester_user_id
                ),
                template_key="message.new_for_customer",
                variables={
                    "shop": shop.name,
                    "code": conversation.code,
                    "link": f"{web}/track/{token}?chat={conversation.business_id}",
                },
                dedupe_key=dedupe,
                request_id=request.id,
                now=now,
                subject=subject_for(conversation.id, "customer"),
                context={**context, "side": "customer"},
            )
        return

    if "shop" in blocks:
        return
    await set_rls_context(session, business_id=conversation.business_id)
    members = await businesses.member_ids(
        session, conversation.business_id, roles=("owner", "manager", "technician")
    )
    leads = await businesses.member_ids(
        session, conversation.business_id, roles=("owner", "manager")
    )
    involved = set(await conversations.shop_senders(session, conversation.id))
    ticket = await _ticket(session, request.customer_ref, request.id)
    if ticket is not None and ticket.technician_user_id:
        involved.add(ticket.technician_user_id)
    categories = await catalog.get_categories(session, [request.category_id])
    item = catalog.category_name(categories[0], shop.lang) if categories else ""
    for user_id in members:
        if user_id not in leads and user_id not in involved:
            continue
        read = await conversations.member_read_seq(session, conversation, user_id)
        burst = f"msg:{conversation.id}:s:{user_id}:{read}:{_bucket(now)}"
        async with system_context(session):
            await notifications.notify_in_app(
                session,
                user_id=user_id,
                kind="message.new",
                params={
                    "conversation_id": str(conversation.id),
                    "business_id": str(conversation.business_id),
                    "item": item,
                },
                dedupe_key=burst,
            )
        phone = await identity.phone_of(session, user_id)
        if phone:
            await notifications.queue(
                session,
                notify,
                recipient=notifications.Recipient(phone, shop.lang, user_id),
                template_key="message.new_for_shop",
                variables={
                    "item": item,
                    "code": conversation.code,
                    "link": f"{web}/shop/{conversation.business_id}/messages/{conversation.id}",
                },
                dedupe_key=f"msg:{message.id}:{user_id}" if relay else burst,
                request_id=request.id,
                now=now,
                subject=subject_for(conversation.id, "shop"),
                context={**context, "side": "shop", "user_id": str(user_id)},
            )


async def _ticket(session: AsyncSession, customer_ref: str, request_id: UUID):  # type: ignore[no-untyped-def]
    async with system_context(session):
        return await tickets.find_for_request(session, customer_ref, request_id)


async def before_delivery(
    session: AsyncSession, settings: Settings, context: dict[str, str]
) -> tuple[bool, str | None]:
    """(recipient already saw it, words to relay or None)."""
    async with system_context(session):
        conversation = await conversations.get(session, UUID(context["conversation_id"]))
        message = await conversations.message(session, UUID(context["message_id"]))
        if conversation is None or message is None or message.hidden_at is not None:
            return True, None
        if context["side"] == "customer":
            seen = conversation.customer_read_seq >= message.seq
        else:
            read = await conversations.member_read_seq(
                session, conversation, UUID(context["user_id"])
            )
            seen = read >= message.seq
        if seen or not settings.whatsapp_relay_message_text or not message.body:
            return seen, None
    return False, f"#{conversation.code}: {message.body}"
