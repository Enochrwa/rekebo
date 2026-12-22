"""Truth Labels (S12-02, ADR-0031): HOW a value is known. One vocabulary for the whole API.

`tests/unit/test_truth_labels.py` walks the OpenAPI document and fails when a response carries a
claim (a health figure, a specification, an estimate) without a `truth_label` beside it.
"""

from typing import Literal, get_args

TruthLabel = Literal["measured", "inspected", "reported", "manufacturer", "estimated"]
TRUTH_LABELS: tuple[str, ...] = get_args(TruthLabel)
