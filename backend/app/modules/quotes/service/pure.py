"""Pure rules of the Honest Quote: hashing, attribution and the five-factor comparison.

No database, no clock: everything here is unit-tested without fixtures.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from app.core.part_grades import PART_GRADES

# 6 = best. A quote's part quality is its WORST part: one used part makes the quote "used".
PART_RANK: dict[str, int] = {g: len(PART_GRADES) - i for i, g in enumerate(PART_GRADES)}
TIER_RANK = {"none": 0, "basic": 1, "verified": 2, "trusted": 3}
ATTRIBUTION_WINDOW = timedelta(days=30)
REPEAT_WINDOW = timedelta(days=365)


def canonical_json(value: Any) -> bytes:
    """Stable bytes for hashing: sorted keys, no spaces, UTF-8, no NaN."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode()


def sha256(value: Any) -> bytes:
    return hashlib.sha256(canonical_json(value)).digest()


def jsonable(value: Any) -> Any:
    """UUIDs and datetimes to strings so a dict can be canonicalised and stored as JSONB."""
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


@dataclass(frozen=True)
class Attribution:
    flag: str  # 'platform' | 'shop_owned'
    basis: str


def attribute(
    *,
    walk_in: bool,
    repeat_customer: bool,
    request_created_at: datetime,
    approved_at: datetime,
) -> Attribution:
    """PRD §5.1, written once on the snapshot and never recomputed.

    Shop-owned (0% commission): the shop opened the request for someone at its counter, or the
    customer had a completed job with this shop in the previous 12 months.
    Platform-attributed: the first contact was a Rekebo request, within 30 days before approval.
    The shop's own QR/WhatsApp link is a third origin that arrives with direct-request links;
    until then it cannot occur.
    """
    if walk_in:
        return Attribution("shop_owned", "walk_in")
    if repeat_customer:
        return Attribution("shop_owned", "completed_job_12m")
    if approved_at - request_created_at > ATTRIBUTION_WINDOW:
        return Attribution("shop_owned", "outside_30_day_window")
    return Attribution("platform", "rekebo_request")


# --- the five factors --------------------------------------------------------------------------


@dataclass(frozen=True)
class Offer:
    """One quote as the comparison sees it."""

    quote_id: UUID
    total_amount: int
    turnaround_hours: int
    warranty_days: int
    part_grades: tuple[str, ...]
    distance_m: int | None
    verification_tier: str


def part_quality(grades: Sequence[str]) -> tuple[str, int] | None:
    if not grades:
        return None
    worst = min(grades, key=lambda g: PART_RANK[g])
    return worst, PART_RANK[worst]


def badges(offers: Sequence[Offer]) -> dict[UUID, list[str]]:
    """Which factors each quote wins. There is deliberately NO overall score: the customer
    weighs the factors. A factor is awarded only when quotes differ on it, and ties share it.
    Needs two quotes or more."""
    out: dict[UUID, list[str]] = {o.quote_id: [] for o in offers}
    if len(offers) < 2:
        return out

    def award(name: str, values: dict[UUID, int | None], *, lower_is_better: bool) -> None:
        known = {k: v for k, v in values.items() if v is not None}
        if len(known) < 2 or len(set(known.values())) < 2:
            return
        best = min(known.values()) if lower_is_better else max(known.values())
        for quote_id, value in known.items():
            if value == best:
                out[quote_id].append(name)

    award("lowest_price", {o.quote_id: o.total_amount for o in offers}, lower_is_better=True)
    award(
        "best_parts",
        {o.quote_id: (q[1] if (q := part_quality(o.part_grades)) else None) for o in offers},
        lower_is_better=False,
    )
    award("fastest", {o.quote_id: o.turnaround_hours for o in offers}, lower_is_better=True)
    award("longest_warranty", {o.quote_id: o.warranty_days for o in offers}, lower_is_better=False)
    award("nearest", {o.quote_id: o.distance_m for o in offers}, lower_is_better=True)
    award(
        "most_trusted",
        {o.quote_id: TIER_RANK.get(o.verification_tier, 0) for o in offers},
        lower_is_better=False,
    )
    return out
