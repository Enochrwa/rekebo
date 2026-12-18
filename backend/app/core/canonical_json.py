"""RFC 8785 (JCS) canonical JSON for the value types Passport events use (ADR-0011, ADR-0025).

Floats are refused on purpose: their canonical form is the hardest part of the RFC and no event
needs one (money is whole units, percentages are integers).
"""

import json
from typing import Any

MAX_SAFE_INT = 2**53 - 1


def canonical_json(value: Any) -> bytes:
    return _encode(value).encode("utf-8")


def _encode(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        if abs(value) > MAX_SAFE_INT:
            raise ValueError("integer outside the interoperable range")
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list | tuple):
        return "[" + ",".join(_encode(v) for v in value) + "]"
    if isinstance(value, dict):
        if not all(isinstance(k, str) for k in value):
            raise TypeError("object keys must be strings")
        # JCS orders keys by their UTF-16 code units.
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(f"{_encode(k)}:{_encode(value[k])}" for k in keys) + "}"
    raise TypeError(f"not canonicalisable: {type(value).__name__}")
