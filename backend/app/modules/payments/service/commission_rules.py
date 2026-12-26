"""Pure rules of commission (ADR-0037). No database, no clock."""

import csv
import io
from collections.abc import Iterable, Sequence

# Change the version whenever the wording changes: every shop is asked again.
TERMS_VERSION = "2026-12"
REVIEW_REASONS = ("own_customer", "walk_in", "repeat_customer", "other")

# Stage 6 gate (product requirements §4).
GATE_MIN_REPAIRS = 30
GATE_COMPLETION_PERCENT = 90  # must be above
GATE_DISPUTE_PERCENT = 2  # must be below


def on_release(*, bps: int, amount: int, earlier: Iterable[tuple[int, int]]) -> int:
    """Commission of a release of `amount`, given (amount, commission) of the releases before it.

    Worked out on the running total so splitting a payout never changes what is charged, and
    rounded down, in the shop's favour."""
    released = charged = 0
    for past_amount, past_commission in earlier:
        released += past_amount
        charged += past_commission
    return max(0, min(amount, (released + amount) * bps // 10_000 - charged))


def rate_text(bps: int) -> str:
    return f"{bps / 100:g}%"


def gate_status(*, sample: int, percent: float | None, above: bool) -> str:
    """'pass', 'fail' or 'not_enough_data'. A small sample never counts as a pass."""
    if percent is None or sample < GATE_MIN_REPAIRS:
        return "not_enough_data"
    if above:
        return "pass" if percent > GATE_COMPLETION_PERCENT else "fail"
    return "pass" if percent < GATE_DISPUTE_PERCENT else "fail"


def to_csv(header: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    """CSV that a spreadsheet will not read as formulas."""

    def safe(value: object) -> object:
        if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + value
        return value

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows([safe(v) for v in row] for row in rows)
    return out.getvalue()
