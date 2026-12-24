from datetime import date
from uuid import UUID

from app.modules.intelligence.service.advisor import Facts, advise
from app.modules.intelligence.service.recommend import Candidate, recommend

A, B = UUID(int=1), UUID(int=2)


def _c(quote_id: UUID, **over: object) -> Candidate:
    base: dict[str, object] = {
        "quote_id": quote_id,
        "price": 30_000,
        "part_rank": 4,
        "hours": 24,
        "warranty_days": 30,
        "distance_m": 1_000,
        "tier_rank": 2,
        "approved_jobs": 3,
    }
    return Candidate(**{**base, **over})  # type: ignore[arg-type]


def test_priority_changes_the_answer() -> None:
    cheap = _c(A, price=20_000, part_rank=2, warranty_days=7)
    good = _c(B, price=40_000, part_rank=6, warranty_days=180)
    assert recommend([cheap, good], "price").picks[0].quote_id == A  # type: ignore[union-attr]
    best = recommend([cheap, good], "quality")
    assert best and best.picks[0].quote_id == B
    assert {"parts", "warranty"} <= set(best.picks[0].strengths)
    assert "price" in best.picks[0].tradeoffs


def test_only_factors_that_differ_and_are_known_count() -> None:
    got = recommend([_c(A, price=20_000, distance_m=None), _c(B)], "balanced")
    assert got and set(got.weights) == {"price"} and got.weights["price"] == 100


def test_needs_two_quotes_and_a_difference() -> None:
    assert recommend([_c(A)], "balanced") is None
    assert recommend([_c(A), _c(B)], "balanced") is None


def test_close_call_is_said_out_loud() -> None:
    got = recommend([_c(A, price=30_000), _c(B, price=30_100)], "balanced")
    assert got and got.close_call


def _facts(**over: object) -> Facts:
    base: dict[str, object] = {
        "repair_cost": 20_000,
        "replacement_cost": 150_000,
        "today": date(2027, 7, 1),
    }
    return Facts(**{**base, **over})  # type: ignore[arg-type]


def test_cheap_repair_of_a_young_phone() -> None:
    got = advise(_facts(age_months=12, condition="works_well"))
    assert got.verdict == "repair" and got.saving == 130_000 and got.confidence == "medium"


def test_old_unsupported_phone_with_a_dear_repair() -> None:
    got = advise(
        _facts(repair_cost=90_000, age_months=80, support_until=date(2027, 1, 1), recent_repairs=3)
    )
    assert got.verdict == "replace"
    assert {r.code for r in got.reasons} >= {"cost_high", "very_old", "support_ended"}


def test_paying_more_than_a_replacement_is_never_repair() -> None:
    got = advise(_facts(repair_cost=200_000, age_months=6, condition="works_well"))
    assert got.verdict == "replace" and got.saving < 0


def test_swollen_battery_is_a_safety_note_not_a_score() -> None:
    got = advise(_facts(battery_swollen=True))
    assert got.safety == ["battery_swollen"] and got.verdict == "repair" and got.confidence == "low"
