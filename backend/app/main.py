import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.metrics import router as metrics_router
from app.api.v1 import (
    arrivals,
    billing,
    cheki,
    cityops,
    commission,
    community,
    conversations,
    deposits,
    devices,
    discovery,
    disputes,
    fleet,
    home,
    intelligence,
    marketplace,
    meta,
    notifications,
    part_orders,
    parts,
    payments,
    privacy,
    push,
    quotes,
    recommendations,
    requests,
    shop_mode,
    social,
    summaries,
    technicians,
    tickets,
    tradeins,
    voice,
)
from app.core.channels import ChannelRegistry
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.errors_report import init_error_reporting
from app.core.field_crypto import FieldCipher
from app.core.headers import BodyLimitMiddleware, SecurityHeadersMiddleware
from app.core.logging import configure_logging
from app.core.metrics import MetricsMiddleware, registry
from app.core.middleware import RequestContextMiddleware
from app.core.payments import PaymentProvider
from app.core.rate_limit import Limits, MemoryCounter, RateLimitMiddleware, RedisCounter
from app.core.scanner import MalwareScanner
from app.core.security import Hasher, JwtKeyring, TokenError, build_keyring
from app.core.storage import ObjectStorage
from app.db.session import dispose_engine, get_sessionmaker
from app.integrations.asr import build_asr_provider
from app.integrations.payments import build_payment_provider
from app.integrations.registry import build_channel_registry
from app.integrations.scanner import NoopScanner
from app.integrations.storage import build_storage
from app.integrations.storage.local import LocalStorage, build_local_storage_router
from app.modules.admin.api import router as admin_router
from app.modules.businesses.api import root as businesses_router
from app.modules.businesses.service import BusinessContext
from app.modules.catalog.api import routers as catalog_routers
from app.modules.devices.service import build_context as build_devices_context
from app.modules.geo.api import router as geo_router
from app.modules.identity.api import router as identity_router
from app.modules.identity.service import IdentityContext
from app.modules.media.api import router as media_router
from app.modules.media.service import MediaContext
from app.modules.notifications.service import NotificationContext
from app.modules.quotes.service import QuotesContext
from app.modules.requests.service import RequestsContext
from app.modules.tickets.service import TicketsContext
from app.workers.handlers import build_deps, build_registry
from app.workers.runner import run as run_dispatcher


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    task: asyncio.Task[None] | None = None
    if settings.jobs_inline_in_api and settings.is_dev:
        registry = build_registry(build_deps(settings, app.state.identity.channels))
        task = asyncio.create_task(
            run_dispatcher(settings, get_sessionmaker(), registry, payments=app.state.payments)
        )
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await dispose_engine()


def _add_rate_limits(app: FastAPI, settings: Settings, keyring: JwtKeyring) -> None:
    def verified_user(token: str) -> str | None:
        try:
            return str(keyring.verify_access_token(token).user_id)
        except TokenError:
            return None

    app.add_middleware(
        RateLimitMiddleware,
        limits=Limits(
            read=settings.rate_limit_read,
            write=settings.rate_limit_write,
            auth=settings.rate_limit_auth,
            webhook=settings.rate_limit_webhook,
            user=settings.rate_limit_user,
        ),
        counter=RedisCounter(settings.redis_url)
        if settings.shared_rate_limits
        else MemoryCounter(),
        trusted_proxy_count=settings.trusted_proxy_count,
        verify_user=verified_user,
        internal_token=settings.internal_api_token,
    )


def create_app(
    settings: Settings | None = None,
    *,
    channels: ChannelRegistry | None = None,
    storage: ObjectStorage | None = None,
    scanner: MalwareScanner | None = None,
    payment_provider: PaymentProvider | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=settings.app_env != "local")
    app = FastAPI(
        title="Rekebo API",
        version=settings.app_version,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/v1/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    hasher = Hasher.from_settings(settings)
    app.state.identity = IdentityContext(
        settings=settings,
        keyring=build_keyring(settings),
        hasher=hasher,
        channels=channels or build_channel_registry(settings),
        cipher=FieldCipher.from_settings(settings),
    )
    app.state.payments = payment_provider or build_payment_provider(settings)
    app.state.asr = build_asr_provider(settings)
    storage = storage or build_storage(settings, hasher)
    media_ctx = MediaContext(settings=settings, storage=storage, scanner=scanner or NoopScanner())
    app.state.media = media_ctx
    app.state.business = BusinessContext(settings=settings, media=media_ctx)
    app.state.requests = RequestsContext(settings, hasher, media_ctx)
    app.state.quotes = QuotesContext(settings, app.state.requests)
    app.state.tickets = TicketsContext(settings, media_ctx)
    app.state.devices = build_devices_context(settings, media_ctx)
    app.state.notifications = NotificationContext(settings, hasher, app.state.identity.channels)
    if settings.rate_limit_enabled:  # added first, so it sits inside CORS, logging and metrics
        _add_rate_limits(app, settings, app.state.identity.keyring)
    if settings.metrics_dir:
        registry.share(settings.metrics_dir)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "If-Match",
            "Accept-Language",
            "X-Client",
            "X-CSRF-Token",
            "X-Guest-Token",
            "traceparent",
        ],
        expose_headers=["X-Request-Id", "ETag", "Retry-After"],
        allow_credentials=True,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(MetricsMiddleware)
    if not isinstance(storage, LocalStorage):  # local dev storage takes raw uploads through the API
        app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_json_body_bytes)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.cookie_secure)
    register_error_handlers(app)

    v1 = APIRouter(prefix="/v1")
    v1.include_router(meta.router)
    # Module routers are registered here as modules come online (one line per module).
    v1.include_router(identity_router)
    v1.include_router(geo_router)
    for r in catalog_routers():
        v1.include_router(r)
    v1.include_router(media_router)
    v1.include_router(businesses_router)
    v1.include_router(discovery.router)
    v1.include_router(admin_router)
    v1.include_router(requests.router)
    v1.include_router(quotes.router)
    v1.include_router(tickets.router)
    v1.include_router(home.router)
    v1.include_router(conversations.router)
    v1.include_router(notifications.router)
    v1.include_router(push.router)
    v1.include_router(shop_mode.router)
    v1.include_router(devices.router)
    v1.include_router(technicians.router)
    v1.include_router(disputes.router)
    v1.include_router(summaries.router)
    v1.include_router(privacy.router)
    v1.include_router(intelligence.router)
    v1.include_router(billing.router)
    v1.include_router(payments.router)
    v1.include_router(deposits.router)
    v1.include_router(commission.router)
    v1.include_router(parts.router)
    v1.include_router(part_orders.router)
    v1.include_router(recommendations.router)
    v1.include_router(marketplace.router)
    v1.include_router(tradeins.router)
    v1.include_router(fleet.router)
    v1.include_router(cheki.router)
    v1.include_router(cityops.router)
    v1.include_router(voice.router)
    v1.include_router(social.router)
    v1.include_router(arrivals.router)
    v1.include_router(community.router)
    if isinstance(storage, LocalStorage):  # dev/test only: Settings forbids it elsewhere
        v1.include_router(build_local_storage_router(storage))
    app.include_router(v1)
    app.include_router(metrics_router)
    init_error_reporting(settings)
    return app


app = create_app()
