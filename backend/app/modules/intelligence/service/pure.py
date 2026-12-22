"""Rules with no I/O: the guided health check, reminder dates and public model statistics."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

# question id -> allowed answers. Clients translate `health.q.<id>` and `health.a.<answer>`.
QUESTIONS: dict[str, tuple[str, ...]] = {
    "powers_on": ("yes", "no"),
    "screen": ("good", "scratched", "cracked", "not_working"),
    "battery": ("good", "drains_fast", "swollen", "not_charging"),
    "charging_port": ("good", "loose", "broken"),
    "heat": ("never", "sometimes", "often"),
    "storage": ("plenty", "low", "full"),
    "updates": ("current", "behind", "unsupported"),
    "sound": ("good", "problem"),
}
# (question, answer) -> (finding code, severity). Anything not listed raises no finding.
RULES: dict[tuple[str, str], tuple[str, str]] = {
    ("powers_on", "no"): ("no_power", "act"),
    ("screen", "scratched"): ("screen_scratched", "watch"),
    ("screen", "cracked"): ("screen_cracked", "act"),
    ("screen", "not_working"): ("screen_dead", "act"),
    ("battery", "drains_fast"): ("battery_wear", "watch"),
    ("battery", "swollen"): ("battery_swollen", "act"),
    ("battery", "not_charging"): ("battery_not_charging", "act"),
    ("charging_port", "loose"): ("port_loose", "watch"),
    ("charging_port", "broken"): ("port_broken", "act"),
    ("heat", "sometimes"): ("runs_warm", "watch"),
    ("heat", "often"): ("overheats", "act"),
    ("storage", "low"): ("storage_low", "watch"),
    ("storage", "full"): ("storage_full", "act"),
    ("updates", "behind"): ("updates_behind", "watch"),
    ("updates", "unsupported"): ("updates_ended", "watch"),
    ("sound", "problem"): ("sound_fault", "watch"),
}


def clean_answers(answers: dict[str, str]) -> dict[str, str] | None:
    """None when a question or answer is unknown, or nothing was answered."""
    if not answers or any(a not in QUESTIONS.get(q, ()) for q, a in answers.items()):
        return None
    return {q: answers[q] for q in QUESTIONS if q in answers}


def assess(answers: dict[str, str]) -> tuple[str, list[dict[str, str]]]:
    findings = [
        {"code": RULES[(q, a)][0], "severity": RULES[(q, a)][1]}
        for q, a in answers.items()
        if (q, a) in RULES
    ]
    findings.sort(key=lambda f: f["severity"] != "act")
    severities = {f["severity"] for f in findings}
    return ("act" if "act" in severities else "watch" if severities else "good"), findings


def passport_fields(answers: dict[str, str]) -> dict[str, object]:
    """The part of a check that goes into the signed history (no screenshot, no free text)."""
    out: dict[str, object] = {}
    if "powers_on" in answers:
        out["powers_on"] = answers["powers_on"] == "yes"
    if "screen" in answers:
        out["screen_state"] = answers["screen"]
    if "battery" in answers:
        out["battery_state"] = answers["battery"]
    return out


# --- reminders ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Plan:
    kind: str
    source_ref: str
    due_at: datetime
    expires_on: date | None = None


def warranty_plan(
    *, seq: int, repaired_at: datetime, warranty_days: int, lead_days: int, now: datetime
) -> Plan | None:
    """A reminder `lead_days` before cover ends; none once it has ended."""
    if warranty_days <= 0:
        return None
    ends = repaired_at.astimezone(UTC) + timedelta(days=warranty_days)
    if ends <= now:
        return None
    due = max(ends - timedelta(days=lead_days), now)
    return Plan("warranty_expiry", f"event:{seq}", due, ends.date())


def battery_plan(*, seq: int, checked_at: datetime, interval_days: int, now: datetime) -> Plan:
    """One reminder per interval since the last check. A new check starts a new cycle."""
    interval = timedelta(days=interval_days)
    cycle = max(1, (now - checked_at) // interval)
    return Plan("battery_check", f"check:{seq}:{cycle}", checked_at + cycle * interval)


# --- model profiles ----------------------------------------------------------------------------


def slugify(*parts: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", " ".join(parts).lower()).strip("-")[:110] or "model"


def localised(items: list[dict[str, str]], lang: str) -> list[str]:
    """The reader's language, else English. Untranslated placeholders are never shown."""
    out = []
    for item in items:
        value = item.get(lang, "")
        out.append(value if value and not value.startswith("[rw-todo]") else item.get("en", ""))
    return [v for v in out if v]


MIN_DEVICES_FOR_STATS = 5


def repair_stats(events: list[tuple[str, str | None]]) -> tuple[int, list[tuple[str, int]]]:
    """(distinct devices repaired, [(component, devices)]). Nothing is published below the
    threshold, per model AND per component, so one owner's repair can never be picked out."""
    by_component: dict[str, set[str]] = {}
    devices: set[str] = set()
    for device, component in events:
        devices.add(device)
        if component:
            by_component.setdefault(component, set()).add(device)
    if len(devices) < MIN_DEVICES_FOR_STATS:
        return 0, []
    rows = [(c, len(d)) for c, d in by_component.items() if len(d) >= MIN_DEVICES_FOR_STATS]
    return len(devices), sorted(rows, key=lambda r: (-r[1], r[0]))
