"""Notification inbox, preferences, one-tap stop, provider webhooks and ops views (S4)."""

import hashlib
import hmac
import json
from datetime import timedelta
from typing import Annotated
from urllib.parse import parse_qs
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Query, Request, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import CurrentPrincipal, StaffPrincipal, require_permission
from app.api.v1 import bridge
from app.core.clock import utcnow
from app.core.errors import AppError, Forbidden, NotFound
from app.core.message_templates import TOPICS
from app.core.pagination import decode_cursor, encode_cursor
from app.db.outbox import enqueue
from app.db.platform import DeadLetter
from app.db.session import DbSession
from app.modules.audit import service as audit
from app.modules.identity import service as identity
from app.modules.notifications import service
from app.modules.notifications.schemas import (
    DeadLetterOut,
    DeliveryStatOut,
    NotificationOut,
    NotificationPage,
    PreferencesIn,
    PreferencesOut,
    StopIn,
)

router = APIRouter()
STOP_WORDS = frozenset({"stop", "hagarika", "arret", "arrêt"})
# The other opt-out words the RURA rules name. They end offers only, and only for someone who
# agreed to offers: "cancel" or "end" in a chat about a repair must still reach the shop.
OFFER_STOP_WORDS = frozenset(
    {"end", "cancel", "unsubscribe", "quit", "desabonner", "se desabonner", "se désabonner"}
)
Ops = Annotated[StaffPrincipal, Depends(require_permission("ops.manage"))]


def _ctx(request: Request) -> service.NotificationContext:
    ctx: service.NotificationContext = request.app.state.notifications
    return ctx


Ctx = Annotated[service.NotificationContext, Depends(_ctx)]


@router.get("/me/notifications", response_model=NotificationPage, tags=["notifications"])
async def inbox(
    session: DbSession,
    principal: CurrentPrincipal,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> NotificationPage:
    decoded = decode_cursor(cursor)
    try:
        before = UUID(decoded["id"]) if decoded else None
    except (KeyError, ValueError) as exc:
        raise AppError("pagination.invalid_cursor", status=400, title="Invalid cursor") from exc
    items, unread = await service.inbox(
        session, user_id=principal.user_id, before=before, limit=limit + 1
    )
    return NotificationPage(
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                params=n.params,
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in items[:limit]
        ],
        unread=unread,
        next_cursor=encode_cursor({"id": str(items[limit - 1].id)}) if len(items) > limit else None,
    )


@router.post("/me/notifications/read-all", status_code=204, tags=["notifications"])
async def read_all(session: DbSession, principal: CurrentPrincipal) -> Response:
    await service.mark_read(session, user_id=principal.user_id, notification_id=None, now=utcnow())
    return Response(status_code=204)


@router.post("/me/notifications/{notification_id}/read", status_code=204, tags=["notifications"])
async def read_one(
    notification_id: UUID, session: DbSession, principal: CurrentPrincipal
) -> Response:
    await service.mark_read(
        session, user_id=principal.user_id, notification_id=notification_id, now=utcnow()
    )
    return Response(status_code=204)


def _prefs_out(p: service.Preferences) -> PreferencesOut:
    return PreferencesOut(
        opted_in=p.opted_in,
        channel_order=p.channel_order,
        quiet_start_min=p.quiet_start_min,
        quiet_end_min=p.quiet_end_min,
        topics_off=p.topics_off,
        topics=list(TOPICS),
    )


@router.get("/me/notification-preferences", response_model=PreferencesOut, tags=["notifications"])
async def get_preferences(
    session: DbSession, ctx: Ctx, principal: CurrentPrincipal
) -> PreferencesOut:
    phone = await identity.phone_of(session, principal.user_id)
    return _prefs_out(
        await service.preferences(session, ctx, user_id=principal.user_id, phone=phone)
    )


@router.put("/me/notification-preferences", response_model=PreferencesOut, tags=["notifications"])
async def put_preferences(
    body: PreferencesIn, session: DbSession, ctx: Ctx, principal: CurrentPrincipal
) -> PreferencesOut:
    phone = await identity.phone_of(session, principal.user_id)
    return _prefs_out(
        await service.update_preferences(
            session,
            ctx,
            user_id=principal.user_id,
            phone=phone,
            opted_in=list(body.opted_in),
            channel_order=list(body.channel_order),
            quiet_start_min=body.quiet_start_min,
            quiet_end_min=body.quiet_end_min,
            topics_off=body.topics_off,
            now=utcnow(),
        )
    )


@router.post(
    "/public/notifications/stop",
    status_code=204,
    tags=["notifications"],
    summary="One-tap stop: the signed link in every message, no login",
)
async def stop(body: StopIn, session: DbSession, ctx: Ctx) -> Response:
    await service.stop_by_token(session, ctx, token=body.token, now=utcnow())
    return Response(status_code=204)


# --- provider webhooks ---------------------------------------------------------------------------


def _secret_matches(supplied: str | None, *accepted: str | None) -> bool:
    """Compare against the current secret and the one being retired (rotation without a gap)."""
    matches = [
        hmac.compare_digest((supplied or "").encode(), value.encode())
        for value in accepted
        if value
    ]
    return any(matches)


# SMS providers can only call a URL, so the secret may arrive in the query string (the edge
# redacts it from logs, see infra/caddy/Caddyfile). Anything that can set a header should.
QuerySecret = Annotated[str | None, Query(max_length=200)]
HeaderSecret = Annotated[str | None, Header(alias="X-Webhook-Secret", max_length=200)]


@router.get("/webhooks/whatsapp", response_class=PlainTextResponse, tags=["webhooks"])
async def whatsapp_subscribe(
    ctx: Ctx,
    mode: Annotated[str, Query(alias="hub.mode")],
    token: Annotated[str, Query(alias="hub.verify_token")],
    challenge: Annotated[str, Query(alias="hub.challenge", max_length=200)],
) -> str:
    expected = ctx.settings.whatsapp_verify_token
    if (
        not expected
        or mode != "subscribe"
        or not hmac.compare_digest(token.encode(), expected.encode())
    ):
        raise Forbidden("webhook.verification_failed")
    return challenge


@router.post("/webhooks/whatsapp", status_code=200, tags=["webhooks"])
async def whatsapp_events(
    request: Request,
    session: DbSession,
    ctx: Ctx,
    background: BackgroundTasks,
    signature: Annotated[str | None, Header(alias="X-Hub-Signature-256")] = None,
) -> Response:
    secret = ctx.settings.whatsapp_app_secret
    if not secret:
        raise NotFound("webhook.disabled")
    raw = await request.body()
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(signature.encode(), expected.encode()):
        raise Forbidden("webhook.bad_signature")
    try:
        payload = json.loads(raw)
        values = [c["value"] for e in payload.get("entry", []) for c in e.get("changes", [])]
        for value in values:
            for status in value.get("statuses", []):
                await service.record_delivery_status(
                    session, provider_ref=str(status["id"]), status=str(status["status"])
                )
            for message in value.get("messages", []):
                kind = str(message.get("type", "text"))
                if kind in ("reaction", "system"):
                    continue
                raw_text = message.get("text", {}).get("body")
                inbound = bridge.Inbound(
                    provider="whatsapp",
                    message_id=str(message.get("id", ""))[:180],
                    phone="+" + str(message["from"]).lstrip("+"),
                    text=None if raw_text is None else str(raw_text),
                    quoted_id=str(message.get("context", {}).get("id") or "") or None,
                )
                await _inbound(request, session, ctx, background, inbound, "whatsapp_reply")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise AppError("webhook.malformed", status=400, title="Malformed payload") from exc
    return Response(status_code=200)


async def _inbound(
    request: Request,
    session: AsyncSession,
    ctx: service.NotificationContext,
    background: BackgroundTasks,
    inbound: bridge.Inbound,
    stop_source: str,
) -> None:
    """A stop word stops; anything else is offered to the chat bridge."""
    word = (inbound.text or "").strip().strip(".!").strip().lower()
    if word in OFFER_STOP_WORDS and await service.has_offer_consent(
        session, ctx, phone=inbound.phone
    ):
        await service.stop_offers(
            session,
            ctx,
            phone_hash=service.phone_hash(ctx, inbound.phone),
            source=stop_source,
            now=utcnow(),
        )
        return
    if word in STOP_WORDS:
        await service.stop_offers(
            session,
            ctx,
            phone_hash=service.phone_hash(ctx, inbound.phone),
            source=stop_source,
            now=utcnow(),
        )
        await service.stop_phone(
            session,
            ctx,
            phone=inbound.phone,
            channels=["whatsapp", "sms"],
            source=stop_source,
            now=utcnow(),
        )
        return
    if not inbound.message_id:
        return
    settings = request.app.state.settings
    hint = await bridge.receive(session, settings, ctx, inbound, now=utcnow())
    if hint is not None:
        background.add_task(bridge.send_hint, ctx.channels, settings, hint)


@router.post(
    "/webhooks/sms-inbound",
    status_code=200,
    tags=["webhooks"],
    summary="Two-way SMS: a reply to a chat message",
)
async def sms_inbound(
    request: Request,
    session: DbSession,
    ctx: Ctx,
    background: BackgroundTasks,
    secret: QuerySecret = None,
    header_secret: HeaderSecret = None,
) -> Response:
    expected = ctx.settings.sms_inbound_secret
    if not expected:
        raise NotFound("webhook.disabled")
    previous = ctx.settings.sms_inbound_secret_previous
    if not _secret_matches(header_secret or secret, expected, previous):
        raise Forbidden("webhook.bad_signature")
    form = parse_qs((await request.body()).decode(errors="replace"))
    sender = form.get("from", [""])[0]
    ref = form.get("id", [""])[0]
    if not sender or not ref:
        raise AppError("webhook.malformed", status=400, title="Malformed payload")
    inbound = bridge.Inbound(
        provider="sms",
        message_id=ref[:180],
        phone="+" + sender.lstrip("+ "),
        text=form.get("text", [""])[0],
    )
    await _inbound(request, session, ctx, background, inbound, "sms_reply")
    return Response(status_code=200)


@router.post("/webhooks/sms-dlr", status_code=200, tags=["webhooks"])
async def sms_delivery_report(
    request: Request,
    session: DbSession,
    ctx: Ctx,
    secret: QuerySecret = None,
    header_secret: HeaderSecret = None,
) -> Response:
    expected = ctx.settings.sms_dlr_secret
    previous = ctx.settings.sms_dlr_secret_previous
    if not expected or not _secret_matches(header_secret or secret, expected, previous):
        raise Forbidden("webhook.bad_signature")
    form = parse_qs((await request.body()).decode(errors="replace"))
    ref = form.get("id", [""])[0]
    mapped = {"Success": "delivered", "Failed": "failed", "Rejected": "failed"}.get(
        form.get("status", [""])[0]
    )
    if ref and mapped:
        await service.record_delivery_status(session, provider_ref=ref, status=mapped)
    return Response(status_code=200)


# --- ops (admin) ----------------------------------------------------------------------------


@router.get("/admin/dead-letters", response_model=list[DeadLetterOut], tags=["admin"])
async def dead_letters(_: Ops, session: DbSession) -> list[DeadLetterOut]:
    rows = await session.execute(select(DeadLetter).order_by(DeadLetter.id.desc()).limit(100))
    return [
        DeadLetterOut(
            id=d.id,
            topic=d.topic,
            attempts=d.attempts,
            error=d.error,
            failed_at=d.failed_at,
            replayed_at=d.replayed_at,
        )
        for d in rows.scalars()
    ]


@router.post("/admin/dead-letters/{dead_id}/replay", status_code=204, tags=["admin"])
async def replay(dead_id: UUID, p: Ops, session: DbSession) -> Response:
    dead = await session.get(DeadLetter, dead_id, with_for_update=True)
    if dead is None:
        raise NotFound("dead_letter.not_found")
    if dead.replayed_at is not None:
        raise AppError("dead_letter.already_replayed", status=409, title="Already replayed")
    if dead.topic == service.SEND_TOPIC:
        await service.requeue(session, log_id=UUID(str(dead.payload["log_id"])))
    await enqueue(session, dead.topic, dict(dead.payload))
    dead.replayed_at = utcnow()
    await audit.record(
        session,
        action="outbox.replay",
        entity_type="dead_letter",
        entity_id=dead.id,
        actor_user_id=p.user_id,
        actor_type="admin",
    )
    return Response(status_code=204)


@router.get("/admin/notification-stats", response_model=list[DeliveryStatOut], tags=["admin"])
async def notification_stats(
    _: Ops,
    session: DbSession,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
) -> list[DeliveryStatOut]:
    rows = await service.delivery_stats(session, since=utcnow() - timedelta(days=days))
    return [DeliveryStatOut(channel=c, status=s, count=n) for c, s, n in rows]
