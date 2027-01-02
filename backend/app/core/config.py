"""Application settings (12-factor). Values come from environment / backend/.env."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_ENVS = ("local", "test")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["local", "test", "staging", "production"] = "local"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    database_url: str = "postgresql+asyncpg://rekebo_app:rekebo_dev_only@localhost:5432/rekebo"
    migrator_database_url: str = (
        "postgresql+asyncpg://rekebo_migrator:rekebo_dev_only@localhost:5432/rekebo"
    )
    # A streaming replica for reports that tolerate being a little old (ADR-0043). Unset: primary.
    database_read_url: str | None = None
    read_replica_max_lag_seconds: int = Field(default=30, ge=1, le=3600)
    # Field-agent payouts (ADR-0042). Off until the founder sets the amount.
    agent_payouts_enabled: bool = False
    agent_payout_rwf: int = Field(default=3000, ge=100, le=1_000_000)
    agent_payout_min_rwf: int = Field(default=0, ge=0)
    redis_url: str = "redis://localhost:6379/0"

    # Client compatibility (ADR-0015): clients below these versions must update.
    min_supported_web_version: str = "0.0.0"
    min_supported_mobile_version: str = "0.0.0"
    maintenance_message: str | None = None
    latest_mobile_version: str | None = None  # newest build on the store: a soft "update" nudge
    shop_mode_enabled: bool = True  # kill switch for the phone's shop mode (S10)
    mobile_store_url: str | None = None  # where "update required" sends people (Play listing)

    # Push (Sprint 9). Expo's push service fans out to FCM/APNs. Local and test never call it.
    push_enabled: bool = True
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    expo_access_token: str | None = None

    cors_allow_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    # --- Identity (ADR-0006) -------------------------------------------------------------
    jwt_issuer: str = "rekebo"
    jwt_audience: str = "rekebo-api"
    jwt_active_kid: str = "dev-1"
    # PEM text or a path to a PEM file holding the Ed25519 signing key. In local/test a key is
    # generated when none is configured; staging/production refuse to start without one.
    jwt_private_key_pem: str | None = None
    jwt_private_key_path: str | None = None
    # Rotation: previous public keys that are still accepted for verification, `{kid: pem}`.
    jwt_verify_keys: dict[str, str] = Field(default_factory=dict)
    access_token_ttl_seconds: int = 15 * 60
    refresh_token_ttl_days: int = 90  # data-model §7: sessions kept 90 days after last use
    # A rotated refresh token presented again within this window is a benign race (two tabs),
    # not theft: the caller is told to retry and the family is NOT revoked.
    refresh_reuse_grace_seconds: int = 10

    # Secret for HMACs (OTP codes, IP hashes). Required outside local/test.
    auth_hmac_key_base64: str | None = None

    otp_channel: Literal["console", "whatsapp", "sms"] = "console"
    otp_ttl_seconds: int = 5 * 60
    otp_max_attempts: int = 5
    otp_phone_limit: int = 3  # requests per phone per window
    otp_phone_window_seconds: int = 10 * 60
    otp_ip_limit: int = 10  # requests per IP per window
    otp_ip_window_seconds: int = 60 * 60
    otp_daily_budget_per_channel: int = 2000  # SMS-pumping defence (security-and-privacy §3)
    # Deterministic code for demos/e2e. Honoured ONLY in local/test.
    otp_dev_fixed_code: str | None = None
    default_country_code: str = "RW"

    # --- Device Passport (Sprint 7, ADR-0025) ---------------------------------------------------
    # 32 random bytes each, base64. Required outside local/test. NEVER change the pepper: the
    # blind index of every stored IMEI depends on it.
    field_encryption_kek_base64: str | None = None
    field_encryption_key_id: str = "kek-1"
    field_retired_keks: dict[str, str] = Field(default_factory=dict)  # {key_id: base64}
    blind_index_pepper_base64: str | None = None
    # Ed25519 key that signs Passport events (not the JWT key).
    passport_signing_key_pem: str | None = None
    passport_signing_key_path: str | None = None
    passport_key_id: str = "passport-1"
    passport_verify_keys: dict[str, str] = Field(default_factory=dict)  # retired {key_id: pem}
    device_register_daily_limit: int = 10  # per account
    device_limit: int = 50  # devices one account may hold
    share_grant_max_days: int = 90
    device_transfer_ttl_hours: int = 48

    # --- Media / object storage (ADR-0007) ---------------------------------------------------
    api_public_url: str = "http://localhost:8000"
    storage_backend: Literal["local", "s3"] = "local"
    storage_local_dir: str = ".data/storage"
    # Where the PUBLIC bucket is served from (CDN / R2 public domain). Local default points at the
    # dev file route of this API.
    storage_public_base_url: str | None = None
    s3_endpoint_url: str | None = None  # Cloudflare R2: https://<account>.r2.cloudflarestorage.com
    s3_region: str = "auto"
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    s3_public_bucket: str = "rekebo-public"
    s3_private_bucket: str = "rekebo-private"
    media_max_upload_bytes: int = 8 * 1024 * 1024
    media_max_pixels: int = 50_000_000
    media_upload_url_ttl_seconds: int = 10 * 60
    media_pending_ttl_seconds: int = 60 * 60
    media_max_pending_per_user: int = 20
    max_businesses_per_user: int = 5
    # Verification & field agents (S3)
    trusted_min_verified_days: int = 30
    agent_daily_onboard_limit: int = 15
    agent_visit_max_distance_m: int = 150
    agent_claim_ttl_days: int = 90

    # --- Notifications (S4) --------------------------------------------------------------
    web_public_url: str = "http://localhost:3000"
    # Paying for a plan inside the mobile app; off until store policy is confirmed (ADR-0032).
    mobile_billing_payments_enabled: bool = False
    # --- Online payment (S16, ADR-0035). `none` leaves only manual mobile money. The sandbox
    # moves no money and is refused in production.
    psp_provider: Literal["none", "sandbox"] = "none"
    psp_webhook_secret: str | None = None  # verifies provider callbacks
    psp_sandbox_fee_bps: int = Field(default=100, ge=0, le=1000)
    psp_intent_ttl_seconds: int = Field(default=15 * 60, ge=60, le=24 * 60 * 60)
    # S17: deposits held by the provider against a repair (ADR-0036). Off by default; money
    # already held can always be released or returned, even when this is off.
    psp_holds_enabled: bool = False
    # S18: off until the Stage 6 decision (ADR-0037). Applies only to deposits asked for later.
    # S22 (Cheki). The fee is paid to the inspector directly; Rekebo books its share as owed.
    cheki_enabled: bool = True

    # --- Sauti voice pilot (S24, ADR-0044). Off until a provider is contracted and reviewed.
    sauti_enabled: bool = False
    asr_provider: Literal["none", "sandbox", "http"] = "none"
    asr_api_url: str | None = None
    asr_api_key: str | None = None
    asr_model: str = "whisper-1"
    asr_timeout_seconds: float = 15.0
    sauti_max_seconds: int = 30
    sauti_max_bytes: int = 700_000  # under the 1 MiB request limit
    sauti_daily_limit: int = 10  # per person
    sauti_global_daily_limit: int = 500  # caps the provider bill
    # Shows the "what this phone says about itself" spike screen (ADR-0045).
    companion_probe_enabled: bool = False
    cheki_fee_rwf: int = Field(default=5000, ge=100, le=1_000_000)
    cheki_platform_bps: int = Field(default=2000, ge=0, le=5000)
    cheki_max_owed_rwf: int = Field(default=20_000, ge=0)
    commission_enabled: bool = False
    commission_bps: int = Field(default=200, ge=1, le=1000)
    hold_parts_max_percent: int = Field(default=70, ge=1, le=100)
    hold_release_grace_hours: int = Field(default=48, ge=0, le=14 * 24)
    psp_hourly_limit: int = Field(default=5, ge=1)  # payment prompts one shop may send per hour
    # Sandbox first: Meta test number / Africa's Talking sandbox. Real traffic needs L-04.
    whatsapp_access_token: str | None = None
    whatsapp_phone_number_id: str | None = None
    whatsapp_api_base: str = "https://graph.facebook.com/v21.0"
    whatsapp_app_secret: str | None = None  # verifies X-Hub-Signature-256
    whatsapp_verify_token: str | None = None  # webhook subscription handshake
    sms_username: str | None = None
    sms_api_key: str | None = None
    sms_sender_id: str | None = None
    sms_api_base: str = "https://api.sandbox.africastalking.com"
    sms_dlr_secret_previous: str | None = None  # accepted while the provider URL is updated
    sms_inbound_secret_previous: str | None = None
    sms_dlr_secret: str | None = None  # Africa's Talking does not sign delivery reports
    sms_inbound_secret: str | None = None  # guards the two-way SMS webhook (unsigned too)
    # Conversations (Sprint 6B, ADR-0024)
    message_thread_limit: int = 20  # per sender per thread in ten minutes
    message_daily_limit: int = 100  # per sender (account or guest phone) in a day
    message_unanswered_limit: int = 10  # customer messages with no answer from the shop
    message_retention_days: int = 730  # text and photos are erased from idle threads after this
    # Put the words of a message into WhatsApp while the recipient's 24-hour window is open.
    # Off until the privacy review (L-04) covers message text leaving the country.
    whatsapp_relay_message_text: bool = False
    # --- Jobs (ADR-0014). `inline` polls the outbox in-process; `dramatiq` needs Redis. ---
    jobs_backend: Literal["inline", "dramatiq"] = "inline"
    jobs_inline_in_api: bool = False  # dev convenience: no separate worker to start
    jobs_poll_seconds: float = 1.0
    # --- Requests (S4-03/04) -------------------------------------------------------------
    request_fanout_size: int = 5
    request_radius_m: int = 15_000
    request_ttl_days: int = 7
    request_daily_limit: int = 5  # per verified phone
    walk_in_daily_limit: int = 40  # requests one shop may open for walk-in customers per day
    quote_max_valid_days: int = 14
    guest_session_ttl_seconds: int = 60 * 60

    # --- Follow, feed and promotions (S29, ADR-0046) -------------------------------------------
    # None = on in local/test, off elsewhere: social work starts when pilot shops are active.
    social_enabled: bool | None = None
    # Promotions by WhatsApp/SMS. Stays off until counsel has confirmed how the RURA rules and
    # Law 058/2021 apply (H-104) and Meta has approved the template (H-106).
    marketing_sends_enabled: bool = False
    marketing_legal_reference: str | None = None  # the written opinion, required outside local/test
    marketing_daily_cap: int = 2  # promotions one person can receive in 24 hours, all shops
    marketing_shop_interval_days: int = 7  # one promotion per shop in this window
    posts_daily_limit: int = 5  # per shop
    follow_limit: int = 200  # per person
    post_retention_days: int = 365  # published posts
    post_removed_retention_days: int = 90  # removed or hidden posts
    # New arrivals (S30, ADR-0047); behind the same switch as the feed.
    arrivals_daily_limit: int = 20  # per shop
    arrival_retention_days: int = 180  # since last change
    arrival_removed_retention_days: int = 90  # removed or hidden
    # Repair stories and public questions (S31, ADR-0048); same switch.
    story_retention_days: int = 730  # published stories
    community_removed_retention_days: int = 90  # declined, withdrawn, hidden or removed

    # --- Staff multi-factor sign-in (S11-02, ADR-0029) -----------------------------------------
    # None = on outside local/test, off inside them (existing role fixtures sign in with a phone
    # code only). Tests of MFA itself set it to True.
    mfa_enforce_staff: bool | None = None
    mfa_window_seconds: int = 12 * 60 * 60  # how long one verification counts for a session
    mfa_max_failures: int = 5  # wrong codes in a row before the factor locks
    mfa_lock_seconds: int = 5 * 60
    mfa_recovery_codes: int = 10

    # --- Observability and request limits (S11-03, S11-01) -------------------------------------
    sentry_dsn: str | None = None  # GlitchTip (Sentry-compatible); unset = reporting off
    sentry_traces_sample_rate: float = 0.0
    metrics_token: str | None = None  # bearer for /metrics; unset = endpoint hidden outside dev
    max_json_body_bytes: int = 1024 * 1024

    # Number of trusted reverse proxies in front of the API (Caddy = 1). 0 ⇒ ignore
    # X-Forwarded-For entirely.
    trusted_proxy_count: int = 0

    # --- Rate limits, requests per minute (S25-05). Generous: one address can be a whole carrier.
    rate_limit_enabled: bool = True
    rate_limit_store: Literal["auto", "memory", "redis"] = "auto"  # auto: redis outside local/test
    rate_limit_read: int = 600
    rate_limit_write: int = 120
    rate_limit_auth: int = 60
    rate_limit_webhook: int = 1200
    rate_limit_user: int = 900
    # Shared with the web server so that its page rendering is not counted as one visitor.
    internal_api_token: str | None = None

    # Where processes leave metric snapshots so that /metrics can add them up (S25-06).
    metrics_dir: str | None = None

    @property
    def psp_signing_secret(self) -> str:
        return self.psp_webhook_secret or "local-sandbox-only"  # required outside local/test

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_dev(self) -> bool:
        return self.app_env in DEV_ENVS

    @property
    def social_on(self) -> bool:
        return self.is_dev if self.social_enabled is None else self.social_enabled

    @property
    def mfa_required_for_staff(self) -> bool:
        return (not self.is_dev) if self.mfa_enforce_staff is None else self.mfa_enforce_staff

    @property
    def cookie_secure(self) -> bool:
        return not self.is_dev

    @property
    def shared_rate_limits(self) -> bool:
        if self.rate_limit_store == "auto":
            return not self.is_dev
        return self.rate_limit_store == "redis"

    @model_validator(mode="after")
    def _guard_dev_only_features(self) -> "Settings":
        if self.sauti_enabled and self.asr_provider == "none":
            raise ValueError("SAUTI_ENABLED needs an ASR_PROVIDER")
        if self.asr_provider == "http" and not self.asr_api_url:
            raise ValueError("ASR_PROVIDER=http needs ASR_API_URL")
        if not self.is_dev:
            if self.asr_provider == "sandbox":
                raise ValueError("ASR_PROVIDER=sandbox hears nothing; only for local/test")
            if self.asr_api_url and not self.asr_api_url.startswith("https://"):
                raise ValueError("ASR_API_URL must use https: it carries people's voices")
        if not self.is_dev:
            if self.marketing_sends_enabled and not self.marketing_legal_reference:
                raise ValueError("MARKETING_SENDS_ENABLED needs MARKETING_LEGAL_REFERENCE (H-104)")
            if self.otp_dev_fixed_code:
                raise ValueError("OTP_DEV_FIXED_CODE is only allowed in local/test")
            if self.psp_provider != "none" and len(self.psp_webhook_secret or "") < 32:
                raise ValueError("PSP_WEBHOOK_SECRET (32+ characters) is required")
            if self.psp_holds_enabled and self.psp_provider == "none":
                raise ValueError("PSP_HOLDS_ENABLED needs a PSP_PROVIDER")
            if self.commission_enabled and not self.psp_holds_enabled:
                raise ValueError("COMMISSION_ENABLED requires PSP_HOLDS_ENABLED")
            if self.psp_provider == "sandbox" and self.app_env == "production":
                raise ValueError("PSP_PROVIDER=sandbox moves no money; not allowed in production")
            if self.otp_channel == "console":
                raise ValueError("OTP_CHANNEL=console is only allowed in local/test")
            if not self.auth_hmac_key_base64:
                raise ValueError("AUTH_HMAC_KEY_BASE64 is required outside local/test")
            if not (self.jwt_private_key_pem or self.jwt_private_key_path):
                raise ValueError("JWT_PRIVATE_KEY_PEM or JWT_PRIVATE_KEY_PATH is required")
            if not (self.field_encryption_kek_base64 and self.blind_index_pepper_base64):
                raise ValueError(
                    "FIELD_ENCRYPTION_KEK_BASE64 and BLIND_INDEX_PEPPER_BASE64 are required"
                )
            if not (self.passport_signing_key_pem or self.passport_signing_key_path):
                raise ValueError(
                    "PASSPORT_SIGNING_KEY_PEM or PASSPORT_SIGNING_KEY_PATH is required"
                )
            if self.otp_channel == "whatsapp" and not (
                self.whatsapp_access_token and self.whatsapp_phone_number_id
            ):
                raise ValueError("WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID are required")
            if self.otp_channel == "sms" and not (self.sms_username and self.sms_api_key):
                raise ValueError("SMS_USERNAME and SMS_API_KEY are required")
            if self.mfa_enforce_staff is False:
                raise ValueError("MFA_ENFORCE_STAFF=false is only allowed in local/test")
            if not self.web_public_url.startswith("https://"):
                raise ValueError("WEB_PUBLIC_URL must be the public https address (message links)")
            if self.storage_backend != "s3":
                raise ValueError("STORAGE_BACKEND=local is only allowed in local/test")
            if not (
                self.s3_access_key_id and self.s3_secret_access_key and self.storage_public_base_url
            ):
                raise ValueError(
                    "S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY and STORAGE_PUBLIC_BASE_URL "
                    "are required"
                )
        return self

    @model_validator(mode="after")
    def _guard_rate_limits(self) -> "Settings":
        if self.internal_api_token and len(self.internal_api_token) < 32:
            raise ValueError("INTERNAL_API_TOKEN must be at least 32 characters")
        if self.is_production and self.rate_limit_enabled and self.trusted_proxy_count < 1:
            # Behind the proxy every visitor would look like the proxy and share one budget.
            raise ValueError("TRUSTED_PROXY_COUNT must be at least 1 when rate limits are on")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
