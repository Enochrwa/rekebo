"""Pure rules for deposits and reconciliation (S17)."""

from datetime import UTC, datetime, timedelta

import pytest
from app.modules.payments.service import hold_rules as rules
from app.modules.payments.service import reconcile
from app.modules.push.service.routes import path_for

NOW = datetime(2027, 8, 2, 9, tzinfo=UTC)
GRACE = timedelta(hours=48)


def test_deposits_never_exceed_the_quote() -> None:
    assert rules.limit_for("parts", total=40_000, committed=0, parts_percent=70) == 28_000
    assert rules.limit_for("completion", total=40_000, committed=28_000, parts_percent=70) == 12_000
    assert rules.limit_for("parts", total=40_000, committed=50_000, parts_percent=70) == 0


def test_a_parts_deposit_waits_for_both_the_status_and_the_photo() -> None:
    def at(milestone: str, status: str, photo: bool) -> datetime | None:
        return rules.release_at(
            milestone, status=status, parts_evidence=photo, now=NOW, grace=GRACE
        )

    assert at("parts", "parts_ordered", False) is None
    assert at("parts", "diagnosed", True) is None
    assert at("parts", "parts_ordered", True) == NOW + GRACE
    assert at("completion", "ready", True) is None
    assert at("completion", "collected", False) == at("parts", "collected", False) == NOW


def test_a_settlement_shares_exactly_what_is_held() -> None:
    assert rules.split(0, [700, 300]) == [(0, 700), (0, 300)]
    assert rules.split(800, [700, 300]) == [(700, 0), (100, 200)]
    with pytest.raises(ValueError):
        rules.split(1001, [700, 300])


HEAD = "reference,type,status,amount,fee,currency\n"


def test_reconciliation_names_every_kind_of_difference() -> None:
    rows = reconcile.parse(
        "\ufeff" + HEAD + "A,collect,succeeded,100,1,rwf\nB,collect,succeeded,90,0,RWF\n"
        "C,refund,succeeded,50,0,RWF\nC,refund,succeeded,50,0,RWF\nD,release,succeeded,10,0,RWF\n"
        "E,collect,failed,10,0,RWF\nF,collect,succeeded,10,0,RWF\n"
    )
    ours = {
        r: reconcile.Row(r, kind, amount, fee, "RWF")
        for r, kind, amount, fee in (
            ("A", "collect", 100, 1),
            ("B", "collect", 100, 0),
            ("C", "refund", 50, 0),
            ("G", "release", 70, 0),
        )
    }
    matched, issues = reconcile.compare(ours, rows, known={"F"})
    assert matched == 2
    assert {(i.reference, i.issue) for i in issues} == {
        ("B", "amount_mismatch"),
        ("C", "duplicate"),
        ("D", "missing_here"),
        ("F", "state_mismatch"),
        ("G", "missing_at_provider"),
    }


@pytest.mark.parametrize(
    "text",
    ["", "a,b\n1,2", HEAD + "A,collect,succeeded,-5,0,RWF", HEAD + "A,gift,succeeded,5,0,RWF"],
)
def test_a_bad_file_is_refused_whole(text: str) -> None:
    with pytest.raises(reconcile.BadFile):
        reconcile.parse(text)


def test_a_deposit_push_opens_the_right_screen() -> None:
    ids = {"business_id": "b1", "ticket_id": "t1", "request_id": "r1"}
    assert path_for("hold.shop_funded", ids) == "/biz/b1/repair?ticketId=t1"
    assert path_for("hold.funded", ids) == "/requests/r1"
