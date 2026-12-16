"""Pure ticket rules: transitions, warranty clock, auto-close, review window."""

import itertools
from datetime import UTC, datetime, timedelta

from app.modules.tickets.service import pure

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def test_a_shop_can_never_complete_a_ticket() -> None:
    assert all("collected" not in pure.next_steps(s) for s in pure.SHOP_TRANSITIONS)


def test_forward_path_and_bench_return() -> None:
    path = [
        "quote_approved",
        "received",
        "diagnosed",
        "parts_ordered",
        "repaired",
        "tested",
        "ready",
    ]
    for a, b in itertools.pairwise(path):
        assert pure.can_shop_move(a, b)
    assert pure.can_shop_move("tested", "repaired")  # failed test goes back to the bench
    assert not pure.can_shop_move("ready", "received")
    assert not pure.can_shop_move("collected", "ready")
    assert not pure.can_shop_move("cancelled", "received")


def test_cancel_is_possible_until_collection() -> None:
    for status in (
        "quote_approved",
        "received",
        "diagnosed",
        "parts_ordered",
        "repaired",
        "tested",
        "ready",
    ):
        assert pure.can_shop_move(status, "cancelled")


def test_warranty_starts_when_the_device_is_back() -> None:
    assert pure.warranty_ends_at(None, 30) is None
    assert pure.warranty_ends_at(T0, 0) is None
    assert pure.warranty_ends_at(T0, 30) == T0 + timedelta(days=30)
    ends = T0 + timedelta(days=30)
    assert pure.warranty_state(None, 30, T0) == "pending"
    assert pure.warranty_state(None, 0, T0) == "none"
    assert pure.warranty_state(ends, 30, T0 + timedelta(days=29)) == "active"
    assert pure.warranty_state(ends, 30, ends) == "expired"


def test_overdue_only_while_not_ready() -> None:
    promised = T0 + timedelta(hours=24)
    late = promised + timedelta(minutes=1)
    assert pure.is_overdue("repaired", promised, late)
    assert not pure.is_overdue("repaired", promised, T0)
    assert not pure.is_overdue("ready", promised, late)
    assert not pure.is_overdue("collected", promised, late)


def test_auto_close_waits_for_the_grace_period() -> None:
    assert not pure.auto_close_due(None, T0)
    assert not pure.auto_close_due(T0, T0 + pure.HANDOVER_GRACE - timedelta(seconds=1))
    assert pure.auto_close_due(T0, T0 + pure.HANDOVER_GRACE)


def test_reviews_need_the_customers_own_confirmation_inside_the_window() -> None:
    assert not pure.review_open(None, None, T0)
    assert not pure.review_open(T0, "auto", T0)
    assert pure.review_open(T0, "customer", T0 + timedelta(days=29))
    assert not pure.review_open(T0, "customer", T0 + pure.REVIEW_WINDOW)
