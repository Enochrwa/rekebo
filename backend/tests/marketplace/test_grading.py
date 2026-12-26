"""The same cases drive the web and mobile preview (packages/validators/fixtures/grading.json)."""

import json
from pathlib import Path

import pytest
from app.modules.marketplace.service.grading import Checks, overstates, supported_grade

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
