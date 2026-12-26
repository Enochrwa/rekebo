"""The same cases drive the web and mobile preview (packages/validators/fixtures/grading.json)."""

import json
from pathlib import Path

import pytest
from app.modules.marketplace.service.grading import Checks, overstates, supported_grade
from app.modules.push.service.copy import topic_of, words
from app.modules.push.service.routes import path_for

CASES = json.loads(
    (Path(__file__).parents[3] / "packages/validators/fixtures/grading.json").read_text()
)


@pytest.mark.parametrize("case", CASES)
def test_shared_cases(case: dict) -> None:  # type: ignore[type-arg]
    assert supported_grade(Checks(**case["checks"])) == case["grade"]


def test_a_seller_may_understate_but_never_overstate() -> None:
    worn = Checks(True, "flawless", "worn", "good", "all_work")
    assert overstates("a", worn) and overstates("b", worn)
    assert not overstates("c", worn) and not overstates("d", worn)


@pytest.mark.parametrize("kind", ["listing.hidden", "listing.confirm_due"])
def test_listing_pushes_open_the_selling_desk(kind: str) -> None:
    assert path_for(kind, {"business_id": "b1"}) == "/biz/b1/sell"
    assert words(kind, "en")[0] == "Your listings" and topic_of(kind) is None
