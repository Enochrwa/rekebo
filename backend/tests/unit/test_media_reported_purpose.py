from uuid import uuid4

import pytest
from app.modules.media.schemas import MediaOut


@pytest.mark.parametrize(
    ("stored", "reported"),
    [("post_photo", "shop_photo"), ("arrival_photo", "shop_photo"), ("evidence", "evidence")],
)
def test_responses_keep_the_v1_purpose_values(stored: str, reported: str) -> None:
    out = MediaOut.model_validate(
        {
            "id": uuid4(),
            "purpose": stored,
            "status": "pending",
            "width": None,
            "height": None,
            "variants": {},
        }
    )
    assert out.purpose == reported
