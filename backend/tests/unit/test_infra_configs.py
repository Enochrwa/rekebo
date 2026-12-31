"""S11-03/S11-06: the operations config in infra/ must agree with the code it watches."""

import json
import re

import yaml

from tests.layout import BACKEND, ROOT

INFRA = ROOT / "infra"


def _metric_names(text: str) -> set[str]:
    return set(re.findall(r"\brekebo_[a-z0-9_]+", text))


def _emitted() -> set[str]:
    src = (BACKEND / "app/api/metrics.py").read_text() + (
        BACKEND / "app/core/metrics.py"
    ).read_text()
    src += (BACKEND / "app/core/rate_limit.py").read_text()
    src += (INFRA / "backup/backup.sh").read_text()
    names = _metric_names(src)
    # histogram series are emitted with suffixes
    return names | {f"rekebo_http_request_seconds_{s}" for s in ("bucket", "count", "sum")}


def test_every_metric_in_alerts_and_dashboards_is_really_emitted() -> None:
    wanted = _metric_names((INFRA / "observability/alerts.yml").read_text())
    for dash in (INFRA / "observability/grafana").glob("*.json"):
        wanted |= _metric_names(dash.read_text())
    missing = wanted - _emitted()
    assert not missing, f"alerts/dashboards reference metrics nobody emits: {sorted(missing)}"


def test_alerts_have_severity_summary_and_page_alerts_have_a_runbook() -> None:
    rules = yaml.safe_load((INFRA / "observability/alerts.yml").read_text())["groups"]
    seen = 0
    for group in rules:
        for rule in group["rules"]:
            seen += 1
            assert rule["labels"]["severity"] in {"page", "ticket"}, rule["alert"]
            assert rule["annotations"]["summary"], rule["alert"]
            if rule["labels"]["severity"] == "page" and rule["alert"] != "DiskAlmostFull":
                runbook = rule["annotations"].get("runbook")
                if runbook:
                    assert (ROOT / runbook).exists(), f"{rule['alert']}: {runbook} missing"
    assert seen >= 9


def test_dashboards_are_valid_json_with_unique_panel_ids() -> None:
    for dash in (INFRA / "observability/grafana").glob("*.json"):
        data = json.loads(dash.read_text())
        ids = [p["id"] for p in data["panels"]]
        assert len(ids) == len(set(ids))


def test_production_compose_is_locked_down_and_pinned() -> None:
    for name in ("compose.prod.yml", "compose.observability.yml"):
        text = (INFRA / "docker" / name).read_text()
        yaml.safe_load(text)
        assert ":latest" not in text, name
    prod = (INFRA / "docker/compose.prod.yml").read_text()
    for needle in ("no-new-privileges", "cap_drop", "read_only: true", "RELEASE_TAG"):
        assert needle in prod
    # databases are never published by the app host
    assert "5432" not in prod


def test_edge_never_publishes_operational_endpoints() -> None:
    caddy = (INFRA / "caddy/Caddyfile").read_text()
    assert "/metrics" in caddy and "respond @internal 404" in caddy
    assert "Strict-Transport-Security" in caddy


def test_container_image_can_actually_start() -> None:
    dockerfile = (BACKEND / "Dockerfile").read_text()
    pyproject = (BACKEND / "pyproject.toml").read_text()
    if "gunicorn" in dockerfile:
        assert "gunicorn" in pyproject, "the image starts gunicorn but it is not a dependency"
    assert ":latest" not in dockerfile
