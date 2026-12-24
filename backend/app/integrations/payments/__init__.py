"""Payment provider adapters. See `app.core.payments` for the port."""

from app.core.config import Settings
from app.core.payments import PaymentProvider
from app.integrations.payments.sandbox import SandboxProvider


def build_payment_provider(settings: Settings) -> PaymentProvider | None:
    """None means online payment is switched off; manual mobile money still works."""
    if settings.psp_provider == "sandbox":
        return SandboxProvider(
            secret=settings.psp_signing_secret, fee_bps=settings.psp_sandbox_fee_bps
        )
    return None


__all__ = ["SandboxProvider", "build_payment_provider"]
