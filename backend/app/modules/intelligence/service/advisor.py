"""Repair-or-Replace Advisor v1 (S15, ADR-0034). Pure rules over figures the person gives and
facts Rekebo already holds. It never guesses a market price."""

from dataclasses import dataclass
from datetime import date

METHOD = "repair-replace-v1"
CONDITIONS = ("works_well", "some_faults", "many_faults")


@dataclass(frozen=True)
class Facts:
    repair_cost: int
    replacement_cost: int
    today: date
    age_months: int | None = None
    condition: str | None = None
    support_until: date | None = None
    recent_repairs: int | None = None  # shop-recorded, last 24 months
    battery_swollen: bool = False


@dataclass(frozen=True)
class Reason:
    code: str
    favours: str  # repair | replace


@dataclass(frozen=True)
class Advice:
    verdict: str  # repair | consider | replace
    cost_percent: int
    saving: int  # replacement minus repair; negative when repairing costs more
    reasons: list[Reason]
    safety: list[str]
    confidence: str  # low | medium


def _cost(ratio: float) -> tuple[int, str, str]:
    if ratio <= 0.25:
        return -3, "cost_small", "repair"
    if ratio <= 0.40:
        return -2, "cost_low", "repair"
    if ratio <= 0.55:
        return -1, "cost_moderate", "repair"
    if ratio <= 0.75:
        return 1, "cost_high", "replace"
    return 3, "cost_very_high", "replace"


def advise(facts: Facts) -> Advice:
    ratio = facts.repair_cost / facts.replacement_cost
    score, code, favours = _cost(ratio)
    reasons = [Reason(code, favours)]
    known = 0

    def add(points: int, code: str) -> None:
        nonlocal score
        score += points
        reasons.append(Reason(code, "replace" if points > 0 else "repair"))

    if facts.age_months is not None:
        known += 1
        if facts.age_months < 24:
            add(-1, "young")
        elif facts.age_months > 72:
            add(2, "very_old")
        elif facts.age_months > 48:
            add(1, "old")
    if facts.support_until is not None:
        known += 1
        days_left = (facts.support_until - facts.today).days
        if days_left < 0:
            add(2, "support_ended")
        elif days_left <= 365:
            add(1, "support_ending")
    if facts.recent_repairs is not None:
        known += 1
        if facts.recent_repairs >= 4:
            add(2, "repaired_often")
        elif facts.recent_repairs >= 2:
            add(1, "repaired_before")
    if facts.condition is not None:
        known += 1
        if facts.condition == "many_faults":
            add(2, "many_faults")
        elif facts.condition == "some_faults":
            add(1, "some_faults")
        else:
            add(-1, "works_well")
    # Paying more than a replacement costs is never a repair recommendation.
    verdict = (
        "replace"
        if ratio > 1
        else "repair"
        if score <= -1
        else "replace"
        if score >= 3
        else "consider"
    )
    return Advice(
        verdict=verdict,
        cost_percent=round(ratio * 100),
        saving=facts.replacement_cost - facts.repair_cost,
        reasons=reasons,
        safety=["battery_swollen"] if facts.battery_swollen else [],
        confidence="medium" if known >= 2 else "low",
    )
