"""Rules with no database: identifiers, labels and redaction."""

import re
from datetime import date

SERIAL = re.compile(r"^[A-Z0-9]{4,30}$")


def clean_imei(raw: str) -> str | None:
    """15 digits with a valid Luhn check digit (spaces, dashes and slashes ignored)."""
    value = re.sub(r"[\s\-/]", "", raw)
    if not re.fullmatch(r"\d{15}", value):
        return None
    total = 0
    for position, digit in enumerate(reversed(value)):
        d = int(digit) * (2 if position % 2 else 1)
        total += d - 9 if d > 9 else d
    return value if total % 10 == 0 else None


def clean_serial(raw: str) -> str | None:
    value = re.sub(r"[\s\-.]", "", raw).upper()
    return value if SERIAL.fullmatch(value) else None


def last4(value: str) -> str:
    return value[-4:]


def month_of(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def shop_is_verified(tier: str) -> bool:
    """Only a checked shop's work is shown as verified history (security-and-privacy §3)."""
    return tier in ("verified", "trusted")
