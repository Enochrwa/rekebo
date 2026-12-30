"""Speech-to-text adapters. See `app.core.speech` for the port."""

from app.core.config import Settings
from app.core.speech import AsrProvider
from app.integrations.asr.http import HttpAsr
from app.integrations.asr.sandbox import SandboxAsr


def build_asr_provider(settings: Settings) -> AsrProvider | None:
    """None means voice is unavailable; typed requests work as always."""
    if settings.asr_provider == "sandbox":
        return SandboxAsr()
    if settings.asr_provider == "http" and settings.asr_api_url:
        return HttpAsr(
            url=settings.asr_api_url,
            api_key=settings.asr_api_key,
            model=settings.asr_model,
            timeout=settings.asr_timeout_seconds,
        )
    return None


__all__ = ["HttpAsr", "SandboxAsr", "build_asr_provider"]
