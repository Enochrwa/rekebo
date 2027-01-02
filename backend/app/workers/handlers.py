"""Outbox topic handlers: the place where requests meet notifications (S4-02, S4-04).

Every handler is idempotent: message and in-app rows carry dedupe keys, fan-out only touches
`open` requests, and `deliver` skips anything already sent."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelRegistry
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.push import PushGateway
from app.core.security import Hasher
from app.db.outbox import enqueue
from app.db.rls import set_rls_context, system_context
from app.integrations.push import build_push_gateway
from app.integrations.registry import build_channel_registry
from app.integrations.storage import build_storage
from app.modules.arrivals import service as arrivals
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.conversations import service as conversations
from app.modules.devices import service as devices
from app.modules.disputes import service as disputes
from app.modules.geo import service as geo
from app.modules.identity import service as identity
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.privacy import service as privacy
from app.modules.push import service as push
from app.modules.push.service import copy as push_copy
from app.modules.quotes import service as quotes
from app.modules.quotes.service.messages import amount_text
from app.modules.requests import service as requests
from app.modules.reviews import service as reviews
from app.modules.social import service as social
from app.modules.summaries import service as summaries
from app.modules.tickets import service as tickets
from app.modules.tickets.service import pure as ticket_rules
from app.workers import arrivals as arrival_alerts
from app.workers import chat_alerts, passport_bridge
from app.workers import holds as deposits
from app.workers import payments as collection
from app.workers import social as offers
from app.workers.dispatcher import Handler, HandlerRegistry, RetryLater

REVIEW_INVITE = "ticket.review_invite"


@dataclass(frozen=True)
class WorkerDeps:
    requests: requests.RequestsContext
    quotes: quotes.QuotesContext
    notifications: notifications.NotificationContext
    devices: devices.DevicesContext
    push: PushGateway


def build_deps(
    settings: Settings,
    channels: ChannelRegistry | None = None,
    push_gateway: PushGateway | None = None,
) -> WorkerDeps:
    hasher = Hasher.from_settings(settings)
    media_ctx = media.MediaContext(
        settings=settings,
        storage=build_storage(settings, hasher),
        scanner=None,  # type: ignore[arg-type]  # workers never process uploads
    )
    requests_ctx = requests.RequestsContext(settings, hasher, media_ctx)
    return WorkerDeps(
        requests=requests_ctx,
        quotes=quotes.QuotesContext(settings, requests_ctx),
        notifications=notifications.NotificationContext(
            settings, hasher, channels or build_channel_registry(settings)
        ),
        devices=devices.build_context(settings, media_ctx),
        push=push_gateway or build_push_gateway(settings),
    )


def build_registry(deps: WorkerDeps) -> HandlerRegistry:
    web = deps.requests.settings.web_public_url.rstrip("/")

    async def request_created(session: AsyncSession, payload: dict[str, object]) -> None:
        await requests.fan_out(
            session, deps.requests, request_id=UUID(str(payload["request_id"])), now=utcnow()
        )

    async def recipient_added(session: AsyncSession, payload: dict[str, object]) -> None:
        request = await requests.load_for_worker(session, UUID(str(payload["request_id"])))
        if request is None or request.status in ("cancelled", "expired"):
            return
        business_id = UUID(str(payload["business_id"]))
        await set_rls_context(session, business_id=business_id)
        shop = await businesses.get_business(session, business_id)
        categories = await catalog.get_categories(session, [request.category_id])
        district = await geo.get_area(session, request.district_id)
        item = catalog.category_name(categories[0], shop.lang) if categories else ""
        area = geo.area_name(district, shop.lang) if district else ""
        for user_id in await businesses.member_ids(
            session, business_id, roles=("owner", "manager")
        ):
            dedupe = f"new:{request.id}:{business_id}:{user_id}"
            async with system_context(session):
                await notifications.notify_in_app(
                    session,
                    user_id=user_id,
                    kind="request.new",
                    params={
                        "request_id": str(request.id),
                        "business_id": str(business_id),
                        "item": item,
                        "district": area,
                    },
                    dedupe_key=dedupe,
                )
            phone = await identity.phone_of(session, user_id)
            if phone:
                await notifications.queue(
                    session,
                    deps.notifications,
                    recipient=notifications.Recipient(phone, shop.lang, user_id),
                    template_key="request.new_for_shop",
                    variables={
                        "item": item,
                        "district": area,
                        "link": f"{web}/shop/{business_id}/requests/{request.id}",
                    },
                    dedupe_key=dedupe,
                    request_id=request.id,
                    now=utcnow(),
                )

    async def tell_customer(
        session: AsyncSession,
        request_id: UUID,
        kind: str,
        params: dict[str, object],
        variables: dict[str, str],
        dedupe: str,
        even_if_approved: bool = False,
    ) -> None:
        request = await requests.load_for_worker(session, request_id)
        if request is None or request.status in ("cancelled", "expired"):
            return
        if request.status == "approved" and not even_if_approved:
            return
        if request.requester_user_id:
            async with system_context(session):
                await notifications.notify_in_app(
                    session,
                    user_id=request.requester_user_id,
                    kind=kind,
                    params={"request_id": str(request.id), **params},
                    dedupe_key=dedupe,
                )
        if request.contact_phone:
            await notifications.queue(
                session,
                deps.notifications,
                recipient=notifications.Recipient(
                    request.contact_phone, request.lang, request.requester_user_id
                ),
                template_key=kind,
                variables={
                    **variables,
                    "link": f"{web}/track/{requests.track_token(deps.requests, request)}",
                },
                dedupe_key=dedupe,
                request_id=request.id,
                now=utcnow(),
            )

    async def request_matched(session: AsyncSession, payload: dict[str, object]) -> None:
        request_id = UUID(str(payload["request_id"]))
        request = await requests.load_for_worker(session, request_id)
        if request is None:
            return
        count = request.recipient_count
        kind = "request.received" if count else "request.unmatched"
        await tell_customer(
            session,
            request_id,
            kind,
            {"count": count},
            {"count": str(count)},
            f"matched:{request_id}",
        )

    async def shop_interested(session: AsyncSession, payload: dict[str, object]) -> None:
        request_id = UUID(str(payload["request_id"]))
        business_id = UUID(str(payload["business_id"]))
        shop = await businesses.get_business(session, business_id)
        await tell_customer(
            session,
            request_id,
            "request.shop_interested",
            {"business_id": str(business_id), "shop": shop.name},
            {"shop": shop.name},
            f"interested:{request_id}:{business_id}",
        )

    async def shop_owners(
        session: AsyncSession, business_id: UUID, kind: str, params: dict[str, object], dedupe: str
    ) -> list[UUID]:
        await set_rls_context(session, business_id=business_id)
        owners = await businesses.member_ids(session, business_id, roles=("owner", "manager"))
        for user_id in owners:
            async with system_context(session):
                await notifications.notify_in_app(
                    session,
                    user_id=user_id,
                    kind=kind,
                    params=params,
                    dedupe_key=f"{dedupe}:{user_id}",
                )
        return owners

    async def item_of(session: AsyncSession, request_id: UUID, lang: str) -> str:
        request = await requests.load_for_worker(session, request_id)
        if request is None:
            return ""
        categories = await catalog.get_categories(session, [request.category_id])
        return catalog.category_name(categories[0], lang) if categories else ""

    async def quote_sent(session: AsyncSession, payload: dict[str, object]) -> None:
        quote = await quotes.load_for_worker(session, UUID(str(payload["quote_id"])))
        if quote is None or quote.status != "sent":
            return
        shop = await businesses.get_business(session, quote.business_id)
        await tell_customer(
            session,
            quote.request_id,
            "quote.received",
            {"quote_id": str(quote.id), "shop": shop.name, "amount": quote.total_amount},
            {"shop": shop.name, "amount": amount_text(quote.total_amount)},
            f"quote-sent:{quote.id}",
        )

    async def quote_approved(session: AsyncSession, payload: dict[str, object]) -> None:
        quote = await quotes.load_for_worker(session, UUID(str(payload["quote_id"])))
        if quote is None:
            return
        shop = await businesses.get_business(session, quote.business_id)
        item = await item_of(session, quote.request_id, shop.lang)
        dedupe = f"quote-approved:{quote.id}"
        owners = await shop_owners(
            session,
            quote.business_id,
            "quote.approved",
            {
                "quote_id": str(quote.id),
                "request_id": str(quote.request_id),
                "business_id": str(quote.business_id),
                "item": item,
            },
            dedupe,
        )
        for user_id in owners:
            phone = await identity.phone_of(session, user_id)
            if phone:
                await notifications.queue(
                    session,
                    deps.notifications,
                    recipient=notifications.Recipient(phone, shop.lang, user_id),
                    template_key="quote.approved_for_shop",
                    variables={
                        "item": item,
                        "link": f"{web}/shop/{quote.business_id}/quotes/{quote.id}",
                    },
                    dedupe_key=f"{dedupe}:{user_id}",
                    request_id=None,
                    now=utcnow(),
                )
        request = await requests.load_for_worker(session, quote.request_id)
        if request is not None:
            await tell_customer(
                session,
                quote.request_id,
                "quote.approved_for_customer",
                {"quote_id": str(quote.id), "shop": shop.name, "amount": quote.total_amount},
                {"shop": shop.name, "amount": amount_text(quote.total_amount)},
                f"quote-approved-customer:{quote.id}",
                even_if_approved=True,
            )

    async def shop_note(session: AsyncSession, payload: dict[str, object], kind: str) -> None:
        quote = await quotes.load_for_worker(session, UUID(str(payload["quote_id"])))
        if quote is None:
            return
        shop = await businesses.get_business(session, quote.business_id)
        await shop_owners(
            session,
            quote.business_id,
            kind,
            {
                "quote_id": str(quote.id),
                "request_id": str(quote.request_id),
                "business_id": str(quote.business_id),
                "item": await item_of(session, quote.request_id, shop.lang),
            },
            f"{kind}:{quote.id}",
        )

    async def quote_declined(session: AsyncSession, payload: dict[str, object]) -> None:
        await shop_note(session, payload, "quote.declined")

    async def quote_not_chosen(session: AsyncSession, payload: dict[str, object]) -> None:
        await shop_note(session, payload, "quote.not_chosen")

    async def quote_expired(session: AsyncSession, payload: dict[str, object]) -> None:
        await shop_note(session, payload, "quote.expired")

    # --- repair tickets (S6-03) ---------------------------------------------------------------

    async def ticket_and_shop(session: AsyncSession, payload: dict[str, object]) -> tuple[Any, Any]:
        ticket = await tickets.load_for_worker(session, UUID(str(payload["ticket_id"])))
        if ticket is None:
            return None, None
        return ticket, await businesses.get_business(session, ticket.business_id)

    async def tell_ticket(
        session: AsyncSession,
        ticket: Any,
        shop: Any,
        kind: str,
        dedupe: str,
    ) -> None:
        await tell_customer(
            session,
            ticket.request_id,
            kind,
            {"ticket_id": str(ticket.id), "shop": shop.name, "status": ticket.status},
            {"shop": shop.name},
            dedupe,
            even_if_approved=True,
        )

    async def ticket_opened(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket, shop = await ticket_and_shop(session, payload)
        if ticket is None:
            return
        await shop_owners(
            session,
            ticket.business_id,
            "ticket.opened",
            {
                "ticket_id": str(ticket.id),
                "business_id": str(ticket.business_id),
                "item": await item_of(session, ticket.request_id, shop.lang),
            },
            f"ticket-opened:{ticket.id}",
        )

    async def ticket_status_changed(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket, shop = await ticket_and_shop(session, payload)
        status = str(payload.get("status"))
        if ticket is None or status not in ticket_rules.MESSAGED_STATUSES:
            return
        await tell_ticket(session, ticket, shop, f"ticket.{status}", f"ticket-{status}:{ticket.id}")

    async def ticket_cancelled(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket, shop = await ticket_and_shop(session, payload)
        if ticket is None:
            return
        if ticket.cancel_reason == "customer_declined":  # the customer cancelled: tell the shop
            await shop_owners(
                session,
                ticket.business_id,
                "ticket.cancelled_by_customer",
                {"ticket_id": str(ticket.id), "business_id": str(ticket.business_id)},
                f"ticket-cancelled-customer:{ticket.id}",
            )
            return
        await tell_ticket(
            session, ticket, shop, "ticket.cancelled", f"ticket-cancelled:{ticket.id}"
        )

    async def ticket_handed_over(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket, shop = await ticket_and_shop(session, payload)
        if ticket is None:
            return
        await tell_ticket(
            session, ticket, shop, "ticket.confirm_collection", f"ticket-confirm:{ticket.id}"
        )

    async def ticket_collected(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket, _shop = await ticket_and_shop(session, payload)
        if ticket is None:
            return
        await shop_owners(
            session,
            ticket.business_id,
            "ticket.collected",
            {
                "ticket_id": str(ticket.id),
                "business_id": str(ticket.business_id),
                "basis": str(payload.get("basis")),
            },
            f"ticket-collected:{ticket.id}",
        )
        if payload.get("basis") == "customer":
            # An invitation a day later, once the phone has proven itself.
            await enqueue(
                session,
                REVIEW_INVITE,
                {"ticket_id": str(ticket.id)},
                available_at=utcnow() + timedelta(hours=24),
            )

    async def record_passport(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket = await tickets.load_for_worker(session, UUID(str(payload["ticket_id"])))
        if ticket is not None:
            await passport_bridge.record_collected(session, deps.devices, ticket)

    async def review_invite(session: AsyncSession, payload: dict[str, object]) -> None:
        ticket, shop = await ticket_and_shop(session, payload)
        if ticket is None or await reviews.for_ticket(session, ticket.id) is not None:
            return
        await tell_ticket(
            session, ticket, shop, "ticket.review_invite", f"review-invite:{ticket.id}"
        )

    async def review_created(session: AsyncSession, payload: dict[str, object]) -> None:
        review = await reviews.load_for_worker(session, UUID(str(payload["review_id"])))
        if review is None:
            return
        await shop_owners(
            session,
            review.business_id,
            "review.created",
            {
                "review_id": str(review.id),
                "business_id": str(review.business_id),
                "rating": review.rating,
            },
            f"review-created:{review.id}",
        )

    async def request_cancelled(session: AsyncSession, payload: dict[str, object]) -> None:
        await quotes.withdraw_for_request(session, UUID(str(payload["request_id"])), now=utcnow())

    async def message_sent(session: AsyncSession, payload: dict[str, object]) -> None:
        await chat_alerts.message_sent(
            session,
            deps.requests,
            deps.notifications,
            conversation_id=UUID(str(payload["conversation_id"])),
            message_id=UUID(str(payload["message_id"])),
        )

    async def send_message(session: AsyncSession, payload: dict[str, object]) -> None:
        phone: str | None = None
        if payload.get("user_id"):
            phone = await identity.phone_of(session, UUID(str(payload["user_id"])))
        elif payload.get("request_id"):
            request = await requests.load_for_worker(session, UUID(str(payload["request_id"])))
            phone = request.contact_phone if request else None
        variables = payload["variables"]
        assert isinstance(variables, dict)
        log_id = UUID(str(payload["log_id"]))
        text: str | None = None
        context = payload.get("context")
        if isinstance(context, dict) and "post_id" in context:
            if not payload.get("user_id") or not await offers.still_worth_sending(
                session,
                post_id=UUID(str(context["post_id"])),
                user_id=UUID(str(payload["user_id"])),
            ):
                await notifications.suppress(session, log_id=log_id, reason="offer_withdrawn")
                return
        elif isinstance(context, dict):
            caught_up, text = await chat_alerts.before_delivery(
                session,
                deps.requests.settings,
                {str(k): str(v) for k, v in context.items()},
            )
            if caught_up:  # they read the thread while this message was held
                await notifications.suppress(session, log_id=log_id, reason="already_read")
                return
        later = await notifications.deliver(
            session,
            deps.notifications,
            log_id=log_id,
            phone=phone,
            variables={str(k): str(v) for k, v in variables.items()},
            now=utcnow(),
            text=text,
        )
        if later is not None:  # an offer that fell into a quiet time waits for the morning
            await enqueue(session, notifications.SEND_TOPIC, payload, available_at=later)

    async def promote(session: AsyncSession, payload: dict[str, object]) -> None:
        after = payload.get("after")
        await offers.fan_out(
            session,
            deps.notifications,
            promotion_id=UUID(str(payload["promotion_id"])),
            after=UUID(str(after)) if after else None,
            now=utcnow(),
        )

    async def send_failed(session: AsyncSession, payload: dict[str, object]) -> None:
        await notifications.give_up(session, log_id=UUID(str(payload["log_id"])))

    # --- Sprint 8: disputes, weekly summary, data export ---------------------------------------

    async def whatsapp_owners(
        session: AsyncSession,
        business_id: UUID,
        template_key: str,
        variables: dict[str, str],
        dedupe: str,
    ) -> None:
        shop = await businesses.get_business(session, business_id)
        await set_rls_context(session, business_id=business_id)
        for user_id in await businesses.member_ids(
            session, business_id, roles=("owner", "manager")
        ):
            phone = await identity.phone_of(session, user_id)
            if phone:
                await notifications.queue(
                    session,
                    deps.notifications,
                    recipient=notifications.Recipient(phone, shop.lang, user_id),
                    template_key=template_key,
                    variables=variables,
                    dedupe_key=f"{dedupe}:{user_id}",
                    request_id=None,
                    now=utcnow(),
                )

    async def tell_dispute(
        session: AsyncSession, dispute: Any, *, to: str, event: str, opened: bool
    ) -> None:
        ticket = await tickets.load_for_worker(session, dispute.ticket_id)
        shop = await businesses.get_business(session, dispute.business_id)
        key = f"dispute:{dispute.id}:{event}"
        if to == "shop":
            kind = "dispute.opened_for_shop" if opened else "dispute.update_for_shop"
            params = {
                "dispute_id": str(dispute.id),
                "business_id": str(dispute.business_id),
                "code": dispute.public_code,
            }
            await shop_owners(session, dispute.business_id, kind, params, key)
            await whatsapp_owners(
                session,
                dispute.business_id,
                kind,
                {
                    "code": dispute.public_code,
                    "link": f"{web}/shop/{dispute.business_id}/disputes/{dispute.id}",
                },
                key,
            )
        elif ticket is not None:
            kind = "dispute.opened_for_customer" if opened else "dispute.update_for_customer"
            await tell_customer(
                session,
                ticket.request_id,
                kind,
                {
                    "ticket_id": str(ticket.id),
                    "dispute_id": str(dispute.id),
                    "shop": shop.name,
                    "code": dispute.public_code,
                },
                {"shop": shop.name, "code": dispute.public_code},
                key,
                even_if_approved=True,
            )

    async def dispute_opened(session: AsyncSession, payload: dict[str, object]) -> None:
        dispute = await disputes.load_for_worker(session, UUID(str(payload["dispute_id"])))
        if dispute is None:
            return
        await tell_dispute(
            session,
            dispute,
            to="shop" if dispute.opened_by == "customer" else "customer",
            event="opened",
            opened=True,
        )

    async def dispute_updated(session: AsyncSession, payload: dict[str, object]) -> None:
        dispute = await disputes.load_for_worker(session, UUID(str(payload["dispute_id"])))
        if dispute is None:
            return
        raw = payload.get("to")
        targets = [str(t) for t in raw] if isinstance(raw, list) else []
        kind = str(payload.get("kind", "update"))
        for target in targets:
            await tell_dispute(session, dispute, to=target, event=f"{kind}:{target}", opened=False)

    async def summary_ready(session: AsyncSession, payload: dict[str, object]) -> None:
        row = await summaries.load_for_worker(session, UUID(str(payload["summary_id"])))
        if row is None or row.notified_at is not None:
            return
        metrics = row.metrics
        key = f"summary:{row.id}"
        params = {
            "summary_id": str(row.id),
            "business_id": str(row.business_id),
            "week_start": row.week_start.isoformat(),
            "customers": int(metrics.get("customers", 0)),  # type: ignore[call-overload]
            "amount": int(metrics.get("value_rwf", 0)),  # type: ignore[call-overload]
        }
        await shop_owners(session, row.business_id, "shop.weekly_summary", params, key)
        await whatsapp_owners(
            session,
            row.business_id,
            "shop.weekly_summary",
            {
                "customers": str(params["customers"]),
                "amount": "RWF " + amount_text(int(params["amount"])),
                "link": f"{web}/shop/{row.business_id}/summary",
            },
            key,
        )
        async with system_context(session):
            row.notified_at = utcnow()

    async def export_requested(session: AsyncSession, payload: dict[str, object]) -> None:
        row = await privacy.run_export(session, UUID(str(payload["export_id"])), now=utcnow())
        if row is not None and row.status == "ready":
            async with system_context(session):
                await notifications.notify_in_app(
                    session,
                    user_id=row.user_id,
                    kind="privacy.export_ready",
                    params={"export_id": str(row.id)},
                    dedupe_key=f"export:{row.id}",
                )

    registry = HandlerRegistry()

    async def push_send(session: AsyncSession, payload: dict[str, object]) -> None:
        """Nudge one person's phones about one in-app notification (S9-04)."""
        user_id = UUID(str(payload["user_id"]))
        kind = str(payload["kind"])
        ids = payload.get("ids")
        now = utcnow()
        async with system_context(session):
            rules = await notifications.push_rules(session, user_id=user_id)
            topic = push_copy.topic_of(kind)
            if topic is not None and topic in rules.topics_off:
                return
            quiet_end = None if payload.get("held") else notifications.is_quiet_now(rules, now)
            if quiet_end is not None:
                await enqueue(
                    session, push.SEND_TOPIC, {**payload, "held": True}, available_at=quiet_end
                )
                return
            outcome = await push.deliver(
                session,
                deps.push,
                user_id=user_id,
                kind=kind,
                ids=ids if isinstance(ids, dict) else {},
                now=now,
            )
        if outcome.failed and not outcome.sent:
            raise RetryLater("push_unavailable")

    async def payment_event(session: AsyncSession, payload: dict[str, object]) -> None:
        await collection.process_event(session, UUID(str(payload["event_row_id"])))

    def holding(inner: Handler) -> Handler:
        """S17: a repair that moved may make held money due, or send it back."""

        async def run(session: AsyncSession, payload: dict[str, object]) -> None:
            await inner(session, payload)
            await deposits.advance_ticket(
                session,
                UUID(str(payload["ticket_id"])),
                settings=deps.requests.settings,
                provider=None
                if deps.requests.settings.psp_provider == "none"
                else deps.requests.settings.psp_provider,
            )

        return run

    registry.register(collection.EVENT_TOPIC, payment_event)
    registry.register(push.SEND_TOPIC, push_send)
    registry.register(requests.CREATED, request_created)
    registry.register(requests.RECIPIENT_ADDED, recipient_added)
    registry.register(requests.MATCHED, request_matched)
    registry.register(requests.SHOP_INTERESTED, shop_interested)
    registry.register(quotes.SENT, quote_sent)
    registry.register(quotes.APPROVED, quote_approved)
    registry.register(quotes.DECLINED, quote_declined)
    registry.register(quotes.NOT_CHOSEN, quote_not_chosen)
    registry.register(quotes.EXPIRED, quote_expired)
    registry.register(requests.CANCELLED, request_cancelled)
    registry.register(tickets.OPENED, ticket_opened)
    registry.register(tickets.STATUS_CHANGED, holding(ticket_status_changed))
    registry.register(tickets.CANCELLED, holding(ticket_cancelled))
    registry.register(tickets.HANDED_OVER, ticket_handed_over)

    async def collected(session: AsyncSession, payload: dict[str, object]) -> None:
        # One transaction: the history and the alerts are written together or retried together.
        await record_passport(session, payload)
        await ticket_collected(session, payload)

    registry.register(tickets.COLLECTED, holding(collected))
    registry.register(REVIEW_INVITE, review_invite)
    registry.register(reviews.CREATED, review_created)

    async def acknowledged(session: AsyncSession, payload: dict[str, object]) -> None:
        """Nobody is told when a review is hidden or replied to; without a handler these events
        used to end up in the dead letters."""

    registry.register(reviews.HIDDEN, acknowledged)
    registry.register(reviews.REPLIED, acknowledged)
    registry.register(conversations.MESSAGE_SENT, message_sent)
    registry.register(disputes.OPENED, dispute_opened)
    registry.register(disputes.UPDATED, dispute_updated)
    registry.register(summaries.READY, summary_ready)
    registry.register(privacy.EXPORT_REQUESTED, export_requested)
    registry.register(notifications.SEND_TOPIC, send_message, on_dead=send_failed)
    registry.register(social.PROMOTE, promote)

    async def arrival_announce(session: AsyncSession, payload: dict[str, object]) -> None:
        after = payload.get("after")
        phase = payload.get("phase")
        await arrival_alerts.announce(
            session,
            arrival_id=UUID(str(payload["arrival_id"])),
            phase=str(phase) if phase else None,
            after=UUID(str(after)) if after else None,
            now=utcnow(),
        )

    async def arrival_changed(session: AsyncSession, payload: dict[str, object]) -> None:
        after = payload.get("after")
        await arrival_alerts.changed(
            session,
            arrival_id=UUID(str(payload["arrival_id"])),
            reason=str(payload["reason"]),
            after=UUID(str(after)) if after else None,
            now=utcnow(),
        )

    registry.register(arrivals.ANNOUNCE, arrival_announce)
    registry.register(arrivals.CHANGED, arrival_changed)
    return registry
