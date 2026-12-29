"""Checklist outcome rules (ADR-0041). Pure; `packages/validators` mirrors them and both are
tested against `packages/validators/fixtures/cheki.json`."""

from collections.abc import Mapping, Sequence
from typing import Any

ANSWERS = ("pass", "fail", "na")


class ChecklistError(ValueError):
    pass


def validate_items(items: Sequence[Mapping[str, Any]]) -> None:
    """A published checklist: unique keys, all three languages, at least one critical item."""
    if not 3 <= len(items) <= 40:
        raise ChecklistError("items")
    keys = [str(i.get("key", "")) for i in items]
    if len(set(keys)) != len(keys) or not all(k.replace("_", "").isalnum() for k in keys):
        raise ChecklistError("keys")
    for item in items:
        labels = item.get("labels") or {}
        if not all(str(labels.get(lang, "")).strip() for lang in ("rw", "en", "fr")):
            raise ChecklistError("labels")
    if not any(i.get("critical") for i in items):
        raise ChecklistError("critical")


def outcome(
    items: Sequence[Mapping[str, Any]], answers: Mapping[str, str], *, identity_match: bool
) -> tuple[str, str]:
    """(grade a-d, result pass|attention|fail). Every item must be answered."""
    if set(answers) != {i["key"] for i in items} or any(a not in ANSWERS for a in answers.values()):
        raise ChecklistError("incomplete")
    failed = [i for i in items if answers[i["key"]] == "fail"]
    skipped = sum(1 for a in answers.values() if a == "na")
    if any(i.get("critical") for i in failed) or len(failed) >= 3:
        grade, result = "d", "fail"
    elif failed:
        grade, result = ("b" if len(failed) == 1 else "c"), "attention"
    else:
        grade, result = "a", "pass"
    if skipped * 2 > len(items) and result == "pass":
        grade, result = "b", "attention"  # most of it was never checked
    if not identity_match:
        result = "fail"  # it may not be the device that was offered
    return grade, result
