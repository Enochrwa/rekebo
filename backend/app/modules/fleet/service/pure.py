"""Fleet rules with no database: limits, roles, spreadsheet safety and dates."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

# Unverified organisations get enough to try Fleet; staff verification raises it (ADR-0040).
DEVICE_LIMIT_UNVERIFIED = 100
DEVICE_LIMIT_VERIFIED = 1000
ORGANISATIONS_PER_PERSON = 3
MEMBERS_MAX = 25
DEPARTMENTS_MAX = 100
IMPORT_ROWS_MAX = 500
# (open or awarded requests at once, devices in one request)
REQUEST_LIMITS = {False: (1, 20), True: (5, 100)}
REQUEST_OPEN_FOR = timedelta(days=14)
CONFIRM_WITHIN = timedelta(days=14)
INVITE_TTL = timedelta(days=14)
MAX_AMOUNT = 100_000_000
# Repairs from which a device is worth weighing against replacing it.
REPEAT_REPAIRS = 3

WRITERS = ("admin", "manager")


@dataclass(frozen=True)
class Limits:
    requests: int
    lines: int


def request_limits(verified: bool) -> Limits:
    return Limits(*REQUEST_LIMITS[verified])


def parse_date(raw: str | None) -> date | None:
    """ISO (2026-03-31) or the day-first form spreadsheets here often use (31/03/2026)."""
    text = (raw or "").strip()
    if not text:
        return None
    for separator in ("/", "."):
        parts = text.split(separator)
        if len(parts) == 3 and len(parts[2]) == 4:
            text = f"{parts[2]}-{parts[1].zfill(2)}-{parts[0].zfill(2)}"
    return date.fromisoformat(text)


def parse_amount(raw: str | None) -> int | None:
    """Whole francs; spaces and thousands commas are fine, decimals and signs are not."""
    text = (raw or "").replace(" ", "").replace("\u00a0", "").replace(",", "")
    if not text:
        return None
    if not text.isascii() or not text.isdigit() or int(text) > 1_000_000_000:
        raise ValueError(raw)
    return int(text)


def cell(value: object) -> str:
    """A spreadsheet must never run a cell: text that starts like a formula is quoted."""
    text = "" if value is None else str(value)
    if isinstance(value, str) and text.lstrip()[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    if any(c in text for c in ',"\n\r'):
        text = '"' + text.replace('"', '""') + '"'
    return text


def to_csv(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [",".join(cell(v) for v in row) for row in (header, *rows)]
    return "\n".join(lines) + "\n"
