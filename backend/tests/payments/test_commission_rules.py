from datetime import UTC, datetime

import pytest
from app.core.errors import AppError
from app.modules.payments.service import commission_rules as rules
from app.modules.payments.service import reconcile
from app.workers.commission import month_window


@pytest.mark.parametrize("parts", [[4000], [1999, 2001], [1, 1, 3998], [49] * 4 + [3804]])
def test_splitting_a_payout_never_charges_more(parts: list[int]) -> None:
    done: list[tuple[int, int]] = []
    for amount in parts:
        done.append((amount, rules.on_release(bps=200, amount=amount, earlier=done)))
    total = sum(c for _, c in done)
    assert total == sum(parts) * 200 // 10_000
    assert all(0 <= c <= a for a, c in done)


def test_small_samples_never_pass_and_thresholds_are_strict() -> None:
    assert rules.gate_status(sample=29, percent=100, above=True) == "not_enough_data"
    assert rules.gate_status(sample=30, percent=90, above=True) == "fail"
    assert rules.gate_status(sample=30, percent=90.1, above=True) == "pass"
    assert rules.gate_status(sample=30, percent=2, above=False) == "fail"
    assert rules.gate_status(sample=30, percent=1.9, above=False) == "pass"


def test_csv_cannot_smuggle_a_formula_and_keeps_numbers() -> None:
    out = rules.to_csv(("a", "b"), [["=1+1", -40]])
    assert out == "a,b\n'=1+1,-40\n"


def test_months_are_kigali_months() -> None:
    start, end = month_window("2026-12")
    assert start.astimezone(UTC) == datetime(2026, 11, 30, 22, tzinfo=UTC)
    assert (end.year, end.month) == (2027, 1)
    with pytest.raises(AppError):
        month_window("2026-00")


def test_reconciliation_compares_commission_only_when_the_file_has_it() -> None:
    ours = {"M": reconcile.Row("M", "release", 1000, 0, "RWF", 20)}
    plain = "reference,type,status,amount,fee,currency\nM,release,succeeded,1000,0,RWF\n"
    assert reconcile.compare(ours, reconcile.parse(plain), known=set())[0] == 1
    wide = (
        "reference,type,status,amount,fee,currency,commission\nM,release,succeeded,1000,0,RWF,9\n"
    )
    matched, issues = reconcile.compare(ours, reconcile.parse(wide), known=set())
    assert matched == 0 and issues[0].issue == "commission_mismatch"
    assert (issues[0].ours, issues[0].theirs) == (20, 9)
