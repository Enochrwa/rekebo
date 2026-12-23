"""Repair Recommendation Engine (S15, ADR-0034). Pure rules, written down so they can be
defended: six factors, fixed weights chosen by the customer's priority, no paid placement.

No score leaves this module. Callers get an order and the reasons for it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

METHOD = "six-factor-v1"
FACTORS = ("price", "parts", "time", "warranty", "distance", "trust")
PRIORITIES: dict[str, dict[str, int]] = {
    "balanced": {"price": 25, "parts": 25, "time": 15, "warranty": 15, "distance": 10, "trust": 10},
    "price": {"price": 50, "parts": 15, "time": 10, "warranty": 10, "distance": 5, "trust": 10},
    "quality": {"price": 10, "parts": 40, "time": 5, "warranty": 25, "distance": 5, "trust": 15},
    "speed": {"price": 15, "parts": 15, "time": 45, "warranty": 5, "distance": 15, "trust": 5},
    "nearby": {"price": 15, "parts": 15, "time": 10, "warranty": 5, "distance": 45, "trust": 10},
}
CLOSE_CALL = 0.03  # nearer than this and we say the two are about equal


@dataclass(frozen=True)
class Candidate:
    quote_id: UUID
    price: int
    part_rank: int | None  # worst part offered; None when the quote has no parts
    hours: int
    warranty_days: int
    distance_m: int | None
    tier_rank: int
    approved_jobs: int


@dataclass(frozen=True)
class Pick:
    quote_id: UUID
    strengths: list[str]
    tradeoffs: list[str]


@dataclass(frozen=True)
class Recommendation:
    picks: list[Pick]  # best first
    weights: dict[str, int]  # only the factors that could tell the quotes apart
    close_call: bool


def _values(factor: str, c: Candidate) -> float | None:
    """Each factor as 'more is better'."""
    if factor == "price":
        return 1 / max(c.price, 1)
    if factor == "parts":
        return None if c.part_rank is None else float(c.part_rank)
    if factor == "time":
        return 1 / max(c.hours, 1)
    if factor == "warranty":
        return float(c.warranty_days)
    if factor == "distance":
        # Half a kilometre either way is the same walk.
        return None if c.distance_m is None else 1 / (c.distance_m + 500)
    return c.tier_rank + min(c.approved_jobs, 10) / 10


def recommend(candidates: Sequence[Candidate], priority: str) -> Recommendation | None:
    """None with fewer than two quotes, or when nothing tells them apart. A factor unknown for
    any quote is left out for all of them: missing data never counts against a shop."""
    if len(candidates) < 2:
        return None
    base = PRIORITIES[priority]
    scored: dict[str, dict[UUID, float]] = {}
    for factor in FACTORS:
        raw = {c.quote_id: _values(factor, c) for c in candidates}
        known = [v for v in raw.values() if v is not None]
        if len(known) < len(candidates) or len(set(known)) < 2:
            continue
        top = max(known)
        scored[factor] = {k: (v / top if v is not None and top else 0.0) for k, v in raw.items()}
    if not scored:
        return None
    total = sum(base[f] for f in scored)
    score = {
        c.quote_id: sum(base[f] * scored[f][c.quote_id] for f in scored) / total for c in candidates
    }
    # Ties break on price, then id, so the same quotes always come out in the same order.
    ranked = sorted(candidates, key=lambda c: (-score[c.quote_id], c.price, str(c.quote_id)))
    picks = []
    for c in ranked:
        best = [f for f in scored if scored[f][c.quote_id] == max(scored[f].values())]
        worst = [f for f in scored if scored[f][c.quote_id] == min(scored[f].values())]
        picks.append(Pick(c.quote_id, best, worst))
    close = score[ranked[0].quote_id] - score[ranked[1].quote_id] < CLOSE_CALL
    weights = {f: round(100 * base[f] / total) for f in scored}
    return Recommendation(picks, weights, close)
