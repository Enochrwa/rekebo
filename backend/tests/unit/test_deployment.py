"""The production wiring (S26, S27-04, S27-05): worker health, preflight, compose and deploy."""

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from app.core.config import Settings
from app.preflight import check
from app.workers import health

from tests.layout import ROOT

COMPOSE = (ROOT / "infra/docker/compose.prod.yml").read_text()


def service(name: str) -> str:
    match = re.search(rf"^  {name}:\n((?:    .*\n)+)", COMPOSE, re.M)
    assert match, name
    return match.group(1)


def test_a_worker_is_alive_only_while_it_beats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("WORKER_HEARTBEAT_FILE", str(tmp_path / "beat"))
    assert not health.is_alive()
    assert health.main([]) == 1
    health.beat()
    assert health.main([]) == 0
    assert not health.is_alive(60, now=time.time() + 120)


def test_an_unwritable_heartbeat_does_not_stop_the_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("WORKER_HEARTBEAT_FILE", "/nonexistent/dir/beat")
    health.beat()


@pytest.mark.parametrize("name", ["worker", "actors"])
def test_workers_replace_the_images_http_health_check(name: str) -> None:
    assert "healthcheck: *worker-health" in service(name)


@pytest.mark.parametrize("name", ["migrate", "preflight"])
def test_one_off_services_are_not_health_checked_or_restarted(name: str) -> None:
    assert "healthcheck: { disable: true }" in service(name)
    assert 'restart: "no"' in service(name)


def test_every_variable_in_the_production_template_is_read_by_the_api() -> None:
    template = (ROOT / "infra/docker/env/prod.env.example").read_text()
    names = re.findall(r"^([A-Z0-9_]+)=", template, re.M)
    assert names
    assert [n for n in names if n.lower() not in Settings.model_fields] == []


def test_preflight_reports_a_missing_key_and_unwired_settings() -> None:
    settings = Settings(_env_file=None, app_env="test", jwt_private_key_pem="not a key")
    errors, warnings = check(settings)
    assert any("JWT" in e for e in errors)
    assert "not a key" not in " ".join(errors)
    assert warnings == []  # local and test run without the production wiring


def test_preflight_passes_a_development_configuration() -> None:
    assert check(Settings(_env_file=None, app_env="test")) == ([], [])


def _fake_docker(tmp_path: Path, *, broken_tag: str) -> dict[str, str]:
    """A `docker` that records each call and fails `up` for one release."""
    log = tmp_path / "calls"
    script = tmp_path / "docker"
    script.write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$RELEASE_TAG ${{*: -8}}" >> "{log}"\n'
        f'if [[ " $* " == *" up "* && "$RELEASE_TAG" == "{broken_tag}" ]]; then exit 1; fi\n'
    )
    script.chmod(0o755)
    return {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "REKEBO_ENV_FILE": str(tmp_path / "prod.env"),
        "REKEBO_STATE_FILE": str(tmp_path / "state/release"),
        "SMOKE_URL": "",
    }


def _deploy(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    bash = shutil.which("bash")
    assert bash
    return subprocess.run(  # noqa: S603 - our own script
        [bash, str(ROOT / "infra/scripts/deploy.sh"), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_a_healthy_release_is_recorded(tmp_path: Path) -> None:
    env = _fake_docker(tmp_path, broken_tag="none")
    result = _deploy(env, "v2")
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "state/release").read_text() == "v2\n"
    calls = (tmp_path / "calls").read_text()
    assert calls.index("preflight") < calls.index("migrate") < calls.index("up -d")


def test_an_unhealthy_release_rolls_back_to_the_recorded_one(tmp_path: Path) -> None:
    env = _fake_docker(tmp_path, broken_tag="v3")
    assert _deploy(env, "v2").returncode == 0
    result = _deploy(env, "v3")
    assert result.returncode == 1
    assert "rolled back to v2" in result.stderr
    assert (tmp_path / "state/release").read_text() == "v2\n"


def test_a_failed_first_release_says_what_to_do(tmp_path: Path) -> None:
    env = _fake_docker(tmp_path, broken_tag="v1")
    result = _deploy(env, "v1")
    assert result.returncode == 1
    assert "rollback.md" in result.stderr
