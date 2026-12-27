"""value-v1 (ADR-0039): ranges come from evidence, or there are none."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.modules.marketplace.service.valuation import Observation, estimate, month_points

NOW = datetime(2027, 3, 15, 12, tzinfo=UTC)
A, B, C = (UUID(int=i) for i in (1, 2, 3))


def seen(price, shop=A, kind="sale", grade="b", days=1):  # type: ignore[no-untyped-def]
    return Observation(price, shop, kind, grade, NOW - timedelta(days=days))


def test_too_little_evidence_gives_nothing() -> None:
    assert estimate([seen(100_000), seen(110_000, B)], grade="b", asof=NOW) is None
    one_shop = [seen(100_000), seen(110_000), seen(120_000)]
    assert estimate(one_shop, grade="b", asof=NOW) is None
    stale = [seen(100_000, days=200), seen(110_000, B, days=200), seen(1, C, days=200)]
    assert estimate(stale, grade="b", asof=NOW) is None


def test_the_middle_half_of_the_same_condition() -> None:
    rows = [seen(80_000), seen(90_000, B), seen(100_000), seen(110_000, B), seen(120_000)]
    rows.append(seen(5_000, C, grade="d"))
    found = estimate(rows, grade="b", asof=NOW)
    assert found and (found.low, found.mid, found.high) == (90_000, 100_000, 110_000)
    assert found.same_grade and found.observations == 5 and found.shops == 2
    assert found.confidence == "low"


def test_confidence_needs_shops_sales_and_the_right_condition() -> None:
    many = [seen(100_000 + i * 1000, (A, B, C)[i % 3]) for i in range(12)]
    high = estimate(many, grade="b", asof=NOW)
    assert high and high.confidence == "high"
    other = estimate(many, grade="a", asof=NOW)
    assert other and not other.same_grade and other.confidence == "low"
    asking = [seen(r.price, r.shop_id, "asking") for r in many]
    only = estimate(asking, grade="b", asof=NOW)
    assert only and only.sales == 0 and only.confidence == "low"


def test_one_shop_cannot_flood_the_market() -> None:
    flood = [seen(900_000, A) for _ in range(30)]
    rows = [*flood, seen(100_000, B), seen(100_000, C)]
    found = estimate(rows, grade="b", asof=NOW)
    assert found and found.observations == 7


def test_history_is_month_ends_then_now() -> None:
    points = month_points(NOW)
    assert len(points) == 6 and points[-1] == NOW
    assert [p.month for p in points] == [10, 11, 12, 1, 2, 3]
    assert points == sorted(points)
