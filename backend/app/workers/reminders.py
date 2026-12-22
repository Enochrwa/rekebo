"""The reminder scheduler (S12-04): plan from Passport facts, then deliver what is due.

Opt-in only. Each reminder goes to the in-app inbox (which nudges push); WhatsApp/SMS follow only
when the person also opted in to those channels, with their quiet hours and topic switches."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.rls import system_context
from app.modules.devices import service as devices
from app.modules.identity import service as identity
from app.modules.intelligence import service as intelligence
from app.modules.notifications import service as notifications

PAGE = 200


async def plan(session: AsyncSession, *, now: datetime) -> int:
    planned, after = 0, None
    while prefs := await intelligence.opted_in(session, after=after, limit=PAGE):
        for pref in prefs:
            for h in await devices.care_histories(session, f"u:{pref.user_id}"):
                await intelligence.plan_for(
                    session,
                    pref,
                    intelligence.DeviceHistory(h.device_id, h.repairs, h.last_check),
                    now=now,
                )
            planned += 1
        after = prefs[-1].id
    return planned


async def deliver(
    session: AsyncSession, ctx: notifications.NotificationContext, *, now: datetime
) -> int:
    web = ctx.settings.web_public_url.rstrip("/")
    sent = 0
    for item in await intelligence.due_reminders(session, now=now, limit=PAGE):
        pref = await intelligence.preferences(session, item.user_id)
        wanted = pref.warranty if item.kind == "warranty_expiry" else pref.battery
        held = await devices.held_devices(session, item.owner_ref)
        if not wanted or item.device_id not in held:
            await intelligence.mark(session, item.id, "cancelled", now=now)
            continue
        key, dedupe = f"reminder.{item.kind}", f"reminder:{item.id}"
        date = item.expires_on.isoformat() if item.expires_on else ""
        async with system_context(session):
            await notifications.notify_in_app(
                session,
                user_id=item.user_id,
                kind=key,
                params={"device_id": str(item.device_id), "date": date},
                dedupe_key=dedupe,
            )
            phone = await identity.phone_of(session, item.user_id)
            if phone:
                variables = {"link": f"{web}/me/devices/{item.device_id}"}
                if date:
                    variables["date"] = date
                await notifications.queue(
                    session,
                    ctx,
                    recipient=notifications.Recipient(
                        phone, await identity.lang_of(session, item.user_id), item.user_id
                    ),
                    template_key=key,
                    variables=variables,
                    dedupe_key=dedupe,
                    request_id=None,
                    now=now,
                )
        await intelligence.mark(session, item.id, "sent", now=now)
        sent += 1
    return sent
