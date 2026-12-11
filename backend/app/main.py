from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import discovery, meta
from app.core.channels import ChannelRegistry
from app.core.config import Settings, get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.scanner import MalwareScanner
from app.core.security import Hasher, build_keyring
from app.core.storage import ObjectStorage
from app.db.session import dispose_engine
from app.integrations.console import ConsoleChannel
from app.integrations.scanner import NoopScanner
from app.integrations.storage import build_storage
from app.integrations.storage.local import LocalStorage, build_local_storage_router
from app.modules.admin.api import router as admin_router
from app.modules.businesses.api import root as businesses_router
from app.modules.businesses.service import BusinessContext
from app.modules.catalog.api import routers as catalog_routers
from app.modules.geo.api import router as geo_router
from app.modules.identity.api import router as identity_router
from app.modules.identity.service import IdentityContext
from app.modules.media.api import router as media_router
from app.modules.media.service import MediaContext


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()


def build_channel_registry(settings: Settings) -> ChannelRegistry:
    """Composition root for outbound channels (ADR-0006). WhatsApp/SMS adapters arrive in S4;
    until then only the dev console channel exists, and Settings forbids it outside local/test."""
    registry = ChannelRegistry()
    if settings.otp_channel == "console":
        registry.register(ConsoleChannel())
    else:
        raise RuntimeError(
            f"OTP_CHANNEL={settings.otp_channel!r} has no adapter yet (lands in Sprint 4)"
        )
    return registry


def create_app(
    settings: Settings | None = None,
    *,
    channels: ChannelRegistry | None = None,
    storage: ObjectStorage | None = None,
    scanner: MalwareScanner | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, json_output=settings.app_env != "local")
    app = FastAPI(
        title="Rekebo API",
        version=settings.app_version,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url="/v1/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    hasher = Hasher.from_settings(settings)
    app.state.identity = IdentityContext(
        settings=settings,
        keyring=build_keyring(settings),
        hasher=hasher,
        channels=channels or build_channel_registry(settings),
    )
    storage = storage or build_storage(settings, hasher)
    media_ctx = MediaContext(settings=settings, storage=storage, scanner=scanner or NoopScanner())
    app.state.media = media_ctx
    app.state.business = BusinessContext(settings=settings, media=media_ctx)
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
            "traceparent",
        ],
        expose_headers=["X-Request-Id", "ETag", "Retry-After"],
        allow_credentials=True,
    )
    app.add_middleware(RequestContextMiddleware)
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
    if isinstance(storage, LocalStorage):  # dev/test only: Settings forbids it elsewhere
        v1.include_router(build_local_storage_router(storage))
    app.include_router(v1)
    return app


app = create_app()
