"""Device Value Tracker rules `value-v1` (ADR-0039). Pure.

Rekebo does not guess market prices (ADR-0034): a range comes only from prices observed here for
the same model. With too little evidence there is no range at all.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

Kind = Literal["verified_sale", "sale", "asking", "trade"]
Confidence = Literal["low", "medium", "high"]

WINDOW = timedelta(days=180)
MIN_OBSERVATIONS = 3
MIN_SHOPS = 2  # one shop alone cannot set "the market"
PER_SHOP = 5  # ... or flood it
HISTORY_MONTHS = 6
ROUND_TO = 500


@dataclass(frozen=True)
class Observation:
    price: int
    shop_id: UUID
    kind: Kind
    grade: str
    at: datetime


@dataclass(frozen=True)
class Range:
    low: int
    mid: int
    high: int
    confidence: Confidence
    observations: int
    shops: int
    sales: int  # money that really changed hands (not asking prices)
    same_grade: bool


def _round(value: float) -> int:
    return max(ROUND_TO, int(value / ROUND_TO + 0.5) * ROUND_TO)


def _quantile(ordered: Sequence[int], q: float) -> float:
    at = (len(ordered) - 1) * q
    low = int(at)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (at - low)


def _usable(rows: Sequence[Observation], asof: datetime) -> list[Observation]:
    seen: dict[UUID, int] = {}
    out = []
    for row in sorted(rows, key=lambda r: r.at, reverse=True):
        if not asof - WINDOW < row.at <= asof or seen.get(row.shop_id, 0) >= PER_SHOP:
            continue
        seen[row.shop_id] = seen.get(row.shop_id, 0) + 1
        out.append(row)
    return out


def _enough(rows: Sequence[Observation]) -> bool:
    return len(rows) >= MIN_OBSERVATIONS and len({r.shop_id for r in rows}) >= MIN_SHOPS


def _confidence(rows: Sequence[Observation], sales: int, same_grade: bool) -> Confidence:
    shops = len({r.shop_id for r in rows})
    if not same_grade or sales == 0:
        return "low"
    if len(rows) >= 10 and shops >= 3 and sales >= 3:
        return "high"
    return "medium" if len(rows) >= 6 else "low"


def estimate(rows: Sequence[Observation], *, grade: str | None, asof: datetime) -> Range | None:
    """The middle half of the prices seen. Same condition first; all conditions (and low
    confidence) when there are too few."""
    usable = _usable(rows, asof)
    same = [r for r in usable if r.grade == grade]
    same_grade = grade is not None and _enough(same)
    chosen = same if same_grade else usable
    if not _enough(chosen):
        return None
    ordered = sorted(r.price for r in chosen)
    sales = sum(r.kind != "asking" for r in chosen)
    return Range(
        low=_round(_quantile(ordered, 0.25)),
        mid=_round(_quantile(ordered, 0.5)),
        high=_round(_quantile(ordered, 0.75)),
        confidence=_confidence(chosen, sales, same_grade),
        observations=len(chosen),
        shops=len({r.shop_id for r in chosen}),
        sales=sales,
        same_grade=same_grade,
    )


def month_points(now: datetime) -> list[datetime]:
    """The end of each of the last months, oldest first; the last point is `now`."""
    points = [now]
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for _ in range(HISTORY_MONTHS - 1):
        points.append(start - timedelta(microseconds=1))
        start = points[-1].replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return points[::-1]
