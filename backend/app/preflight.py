"""`python -m app.preflight`: would this configuration start, and is it wired?

Run it on the app host before a release. It loads the settings and both signing keys exactly as
the API does, without touching the database or the network, and prints no secret values.
"""

import sys

from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import build_keyring
from app.core.signing import EventSigner


def check(settings: Settings) -> tuple[list[str], list[str]]:
    """(errors, warnings). Errors stop a release; warnings work but not as intended."""
    errors: list[str] = []
    warnings: list[str] = []
    for name, load in (("JWT", build_keyring), ("Passport", EventSigner.from_settings)):
        try:
            load(settings)
        except (OSError, RuntimeError, ValueError) as exc:
            errors.append(f"{name} signing key cannot be loaded ({type(exc).__name__})")
    if not settings.is_dev:
        if not settings.internal_api_token:
            warnings.append(
                "INTERNAL_API_TOKEN is unset: every page view is rate limited as one visitor"
            )
        if settings.trusted_proxy_count < 1:
            warnings.append("TRUSTED_PROXY_COUNT is 0: visitors share the proxy's rate limit")
        if not settings.metrics_token:
            warnings.append("METRICS_TOKEN is unset: monitoring cannot read /metrics")
    return errors, warnings


def main() -> int:
    try:
        settings = Settings()
    except ValidationError as exc:
        # Messages only: the rejected input would carry secrets.
        for error in exc.errors(include_input=False, include_url=False, include_context=False):
            where = ".".join(str(part) for part in error["loc"]) or "settings"
            print(f"ERROR {where}: {error['msg']}", file=sys.stderr)
        return 1
    errors, warnings = check(settings)
    for message in warnings:
        print(f"WARN {message}")
    for message in errors:
        print(f"ERROR {message}", file=sys.stderr)
    if not errors:
        print(f"preflight ok ({settings.app_env})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
