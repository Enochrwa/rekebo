"""E.164 phone normalisation (ADR-0010). Mirrors `normalisePhone` in packages/validators;
both are tested against the shared fixture packages/validators/fixtures/phone-cases.json."""

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumberFormat


def normalise_phone(raw: str, default_region: str = "RW") -> str | None:
    """Return the E.164 form of a *valid* number, or None. Never raises."""
    candidate = raw.strip()
    if not candidate or len(candidate) > 32:
        return None
    try:
        parsed = phonenumbers.parse(candidate, default_region)
    except NumberParseException:
        return None
    if not phonenumbers.is_valid_number(parsed):
        return None
    return phonenumbers.format_number(parsed, PhoneNumberFormat.E164)


def mask_phone(e164: str) -> str:
    """For support screens only (never logs): +250 78• ••• 456."""
    if len(e164) < 8:
        return "•••"
    return f"{e164[:4]}{'•' * (len(e164) - 7)}{e164[-3:]}"
