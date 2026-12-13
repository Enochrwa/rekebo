"""Outbox topic handlers: the place where requests meet notifications (S4-02, S4-04).

Every handler is idempotent: message and in-app rows carry dedupe keys, fan-out only touches
`open` requests, and `deliver` skips anything already sent."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.channels import ChannelRegistry
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.security import Hasher
from app.db.rls import set_rls_context, system_context
from app.integrations.registry import build_channel_registry
from app.integrations.storage import build_storage
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.geo import service as geo
from app.modules.identity import service as identity
from app.modules.media import service as media
from app.modules.notifications import service as notifications
from app.modules.requests import service as requests
from app.workers.dispatcher import HandlerRegistry


@dataclass(frozen=True)
class WorkerDeps:
    requests: requests.RequestsContext
    notifications: notifications.NotificationContext


def build_deps(settings: Settings, channels: ChannelRegistry | None = None) -> WorkerDeps:
    hasher = Hasher.from_settings(settings)
    media_ctx = media.MediaContext(
        settings=settings,
        storage=build_storage(settings, hasher),
        scanner=None,  # type: ignore[arg-type]  # workers never process uploads
    )
    return WorkerDeps(
        requests=requests.RequestsContext(settings, hasher, media_ctx),
        notifications=notifications.NotificationContext(
            settings, hasher, channels or build_channel_registry(settings)
        ),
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
                        "link": f"{web}/dashboard/{business_id}/requests/{request.id}",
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
    ) -> None:
        request = await requests.load_for_worker(session, request_id)
        if request is None or request.status in ("cancelled", "expired"):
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

    async def send_message(session: AsyncSession, payload: dict[str, object]) -> None:
        phone: str | None = None
        if payload.get("user_id"):
            phone = await identity.phone_of(session, UUID(str(payload["user_id"])))
        elif payload.get("request_id"):
            request = await requests.load_for_worker(session, UUID(str(payload["request_id"])))
            phone = request.contact_phone if request else None
        variables = payload["variables"]
        assert isinstance(variables, dict)
        await notifications.deliver(
            session,
            deps.notifications,
            log_id=UUID(str(payload["log_id"])),
            phone=phone,
            variables={str(k): str(v) for k, v in variables.items()},
            now=utcnow(),
        )

    async def send_failed(session: AsyncSession, payload: dict[str, object]) -> None:
        await notifications.give_up(session, log_id=UUID(str(payload["log_id"])))

    registry = HandlerRegistry()
    registry.register(requests.CREATED, request_created)
    registry.register(requests.RECIPIENT_ADDED, recipient_added)
    registry.register(requests.MATCHED, request_matched)
    registry.register(requests.SHOP_INTERESTED, shop_interested)
    registry.register(notifications.SEND_TOPIC, send_message, on_dead=send_failed)
    return registry
