"""Every topic the app enqueues must have a handler, or its events end up in the dead letters."""

import importlib
import re
from pathlib import Path

APP = Path(__file__).parents[2] / "app"
ALIASES = {"collection": "payments"}  # how handlers.py names the payment flow module


def _value(module: str, name: str) -> str:
    base = "app.workers" if module == "payments" else "app.modules"
    path = f"{base}.{module}" if module == "payments" else f"{base}.{module}.service"
    return str(getattr(importlib.import_module(path), name))


def test_every_enqueued_topic_has_a_handler() -> None:
    handlers = (APP / "workers" / "handlers.py").read_text()
    registered = {
        _value(ALIASES.get(module, module), name)
        for module, name in re.findall(r"registry\.register\(\s*(\w+)\.([A-Z_]+)", handlers)
    }
    enqueued = {}
    for path in (APP / "modules").glob("*/service/__init__.py"):
        module = path.parts[-3]
        for name in set(re.findall(r"enqueue\(\s*session,\s*([A-Z_]+)", path.read_text())):
            enqueued[f"{module}.{name}"] = _value(module, name)
    assert enqueued, "the scan found nothing"
    assert {k: v for k, v in enqueued.items() if v not in registered} == {}
