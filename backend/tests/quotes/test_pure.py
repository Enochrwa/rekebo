from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.modules.quotes.service import pure

T0 = datetime(2027, 2, 1, tzinfo=UTC)


def test_attribution_rules() -> None:
    def a(**o):  # type: ignore[no-untyped-def]
        base = {
            "walk_in": False,
            "repeat_customer": False,
            "request_created_at": T0,
            "approved_at": T0 + timedelta(days=2),
        }
        return pure.attribute(**{**base, **o})

    assert a().flag == "platform"
    assert a(walk_in=True).basis == "walk_in"
    assert a(repeat_customer=True).flag == "shop_owned"
    assert a(approved_at=T0 + timedelta(days=31)).basis == "outside_30_day_window"


def offer(
    price: int, hours: int, warranty: int, grades: tuple[str, ...], dist: int | None, tier="basic"
):  # type: ignore[no-untyped-def]
    return pure.Offer(uuid4(), price, hours, warranty, grades, dist, tier)


def test_badges_are_per_factor_and_never_a_score() -> None:
    cheap = offer(20000, 48, 0, ("aftermarket_b",), 900)
    best = offer(45000, 24, 90, ("genuine",), 2000, "trusted")
    won = pure.badges([cheap, best])
    assert won[cheap.quote_id] == ["lowest_price", "nearest"]
    assert set(won[best.quote_id]) == {"best_parts", "fastest", "longest_warranty", "most_trusted"}


def test_no_badges_for_one_quote_or_ties() -> None:
    one = offer(1000, 1, 1, (), None)
    assert pure.badges([one]) == {one.quote_id: []}
    a, b = offer(1000, 24, 30, (), None), offer(1000, 24, 30, (), None)
    assert pure.badges([a, b]) == {a.quote_id: [], b.quote_id: []}


def test_part_quality_is_the_worst_part() -> None:
    assert pure.part_quality(["genuine", "used"]) == ("used", 1)
    assert pure.part_quality([]) is None


def test_hash_is_stable_across_key_order() -> None:
    assert pure.sha256({"a": 1, "b": [1, 2]}) == pure.sha256({"b": [1, 2], "a": 1})
