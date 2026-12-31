"""`/metrics` for Prometheus (S11-03). Not part of /v1; guarded by a bearer token and meant to be
scraped over the private network only (Caddy does not publish it)."""

import hmac

from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import text

from app.core.config import Settings
from app.core.errors import NotFound, Unauthorized
from app.core.metrics import registry
from app.db.session import DbSession

router = APIRouter(include_in_schema=False)

_GAUGES = {
    "rekebo_outbox_pending": "SELECT count(*) FROM outbox WHERE processed_at IS NULL",
    "rekebo_outbox_oldest_pending_seconds": (
        "SELECT coalesce(extract(epoch FROM now() - min(available_at)), 0) FROM outbox "
        "WHERE processed_at IS NULL AND available_at < now()"
    ),
    "rekebo_dead_letters_total": "SELECT count(*) FROM dead_letters",
    "rekebo_messages_failed_1h": (
        "SELECT count(*) FROM notification_log WHERE status = 'failed' "
        "AND created_at > now() - interval '1 hour'"
    ),
    "rekebo_messages_sent_1h": (
        "SELECT count(*) FROM notification_log WHERE status IN ('sent','delivered','read') "
        "AND created_at > now() - interval '1 hour'"
    ),
    # Age of the worker's stamp on the primary: a large value means the replica routing is
    # judging lag against a stale stamp (the worker stopped).
    "rekebo_heartbeat_age_seconds": (
        "SELECT extract(epoch FROM now() - at) FROM replica_heartbeat WHERE id = 1"
    ),
    "rekebo_otp_challenges_1h": (
        "SELECT count(*) FROM otp_challenges WHERE created_at > now() - interval '1 hour'"
    ),
}


@router.get("/metrics", response_class=PlainTextResponse)
async def metrics(request: Request, session: DbSession) -> PlainTextResponse:
    settings: Settings = request.app.state.settings
    if not settings.metrics_token:
        if not settings.is_dev:
            raise NotFound("not_found")
    else:
        supplied = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not hmac.compare_digest(supplied, settings.metrics_token):
            raise Unauthorized("auth.invalid_token")
    gauges: dict[str, float] = {}
    for name, sql in _GAUGES.items():
        gauges[name] = float((await session.execute(text(sql))).scalar_one() or 0)
    return PlainTextResponse(
        registry.aggregated().render(gauges), media_type="text/plain; version=0.0.4"
    )
