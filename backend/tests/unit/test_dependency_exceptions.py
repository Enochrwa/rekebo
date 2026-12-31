"""Each ignored advisory needs the reason it cannot reach us to stay true (S25-07)."""

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]


def test_pillow_imagemath_is_never_used() -> None:
    """CVE-2026-137940 is in ImageMath. CI ignores it only while nothing here uses that module."""
    uses = [
        str(path.relative_to(BACKEND))
        for folder in ("app", "scripts", "migrations")
        for path in (BACKEND / folder).rglob("*.py")
        if re.search(r"\bImageMath\b", path.read_text())
    ]
    assert uses == []
