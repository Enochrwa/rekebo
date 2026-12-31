"""S25-06: several gunicorn workers, one set of numbers."""

import json
import subprocess
import sys
from pathlib import Path

from app.core.metrics import Registry

WORKER = """
import sys
from app.core.metrics import Registry
r = Registry()
r.share(sys.argv[1])
r.observe("GET", "/v1/x", 200, 0.01)
r.inc("rekebo_rate_limited_total", bucket="read")
r.flush()
"""


def _value(rendered: str, start: str) -> str:
    return next(line for line in rendered.splitlines() if line.startswith(start)).rsplit(" ", 1)[1]


def test_counts_from_other_and_finished_processes_are_added(tmp_path: Path) -> None:
    for _ in range(2):  # two workers that have since been recycled
        subprocess.run([sys.executable, "-c", WORKER, str(tmp_path)], check=True)  # noqa: S603
    mine = Registry()
    mine.share(str(tmp_path))
    mine.observe("GET", "/v1/x", 200, 3.0)

    for _ in range(2):  # scraping twice must not count anything twice
        out = mine.aggregated().render()
        assert _value(out, "rekebo_http_requests_total") == "3"
        assert _value(out, "rekebo_http_request_seconds_count") == "3"
        assert (
            _value(out, 'rekebo_http_request_seconds_bucket{method="GET",route="/v1/x",le="0.025"}')
            == "2"
        )
        assert _value(out, 'rekebo_rate_limited_total{bucket="read"}') == "2"
    names = sorted(p.name for p in tmp_path.glob("*.json"))
    assert len(names) == 2 and "archive.json" in names  # finished workers were folded away


def test_a_damaged_file_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "1-bad.json").write_text("{not json")
    mine = Registry()
    mine.share(str(tmp_path))
    mine.inc("x_total")
    assert "x_total 1" in mine.aggregated().render()
    assert json.loads(next(tmp_path.glob("[0-9]*-????????.json")).read_text())["counters"]


def test_without_a_directory_nothing_is_written() -> None:
    r = Registry()
    r.inc("x_total")
    assert r.aggregated() is r
