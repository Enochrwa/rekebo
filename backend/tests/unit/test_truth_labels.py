"""S12-02: no API response may carry a claim without saying how it is known."""

from typing import Any

from app.core.truth import TRUTH_LABELS
from app.main import create_app

# A response schema with any of these fields is making a claim about a device or its history.
CLAIM_FIELDS = {
    "battery_health_pct",
    "battery_state",
    "screen_state",
    "health_score",
    "specs",
    "overall",
    "findings",
    "grams",
    "estimate",
    "devices_repaired",
}
# Schemas that are labelled by their parent, or are not claims. Each needs a reason.
EXEMPT = {
    "EventDetails": "nested in PassportEventOut, which carries the event's truth_label",
    "FindingOut": "nested in HealthCheckOut, which carries truth_label",
}


def _inputs(spec: dict[str, Any]) -> set[str]:
    """Schemas reachable from request bodies: what a person tells us is not yet a claim."""
    schemas = spec["components"]["schemas"]
    seen: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            ref = node.get("$ref")
            if ref:
                name = ref.rsplit("/", 1)[1]
                if name not in seen:
                    seen.add(name)
                    walk(schemas[name])
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for path in spec["paths"].values():
        for op in path.values():
            walk(op.get("requestBody", {}))
    return seen


def test_every_claim_in_a_response_is_labelled() -> None:
    spec = create_app().openapi()
    inputs = _inputs(spec)
    bare = sorted(
        name
        for name, schema in spec["components"]["schemas"].items()
        if name not in inputs
        and name not in EXEMPT
        and CLAIM_FIELDS & set(schema.get("properties", {}))
        and "truth_label" not in schema.get("properties", {})
    )
    assert not bare, f"Add a truth_label (or an exemption with a reason) to: {bare}"


def test_the_api_speaks_one_vocabulary_of_labels() -> None:
    spec = create_app().openapi()
    for name, schema in spec["components"]["schemas"].items():
        values = schema.get("properties", {}).get("truth_label", {}).get("enum")
        if values:
            assert set(values) <= set(TRUTH_LABELS), name
