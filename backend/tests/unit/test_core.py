import time

from app.core.logging import scrub
from app.core.public_code import ALPHABET, LENGTH, new_public_code, normalise_public_code
from app.db.uuid7 import uuid7


def test_uuid7_version_variant_and_ordering() -> None:
    a = uuid7()
    time.sleep(0.003)
    b = uuid7()
    assert a.version == 7 and b.version == 7
    assert a.variant == "specified in RFC 4122"
    assert a < b


def test_public_code_shape_and_normalisation() -> None:
    code = new_public_code()
    assert len(code) == LENGTH and all(c in ALPHABET for c in code)
    assert normalise_public_code(code.lower()) == code
    assert normalise_public_code("O" * 12) == "0" * 12
    assert normalise_public_code("short") is None
    assert normalise_public_code("U" * 12) is None  # U is not in the alphabet


def test_scrub_redacts_keys_and_embedded_phone_numbers() -> None:
    out = scrub(
        {
            "phone": "+250788123456",
            "event": "otp sent to +250788123456 ok",
            "nested": {"imei": "356938035643809", "keep": 1},
            "request_id": "abc",
        }
    )
    assert out["phone"] == "[redacted]"
    assert "250788" not in out["event"]
    assert out["nested"]["imei"] == "[redacted]" and out["nested"]["keep"] == 1
    assert out["request_id"] == "abc"
