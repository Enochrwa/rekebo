"""Condition grades A-D (ADR-0038). Pure rules, shared by what a seller declares and what an
inspection finds, so the two are always comparable. A is best."""

from dataclasses import dataclass
from typing import Literal

Grade = Literal["a", "b", "c", "d"]
GRADES: tuple[Grade, ...] = ("a", "b", "c", "d")

ScreenState = Literal["flawless", "light_marks", "scratched", "cracked", "none"]
BodyState = Literal["flawless", "light_marks", "worn", "damaged"]
BatteryState = Literal["good", "fair", "weak", "unknown", "none"]
FunctionsState = Literal["all_work", "minor_fault", "major_fault"]


@dataclass(frozen=True)
class Checks:
    powers_on: bool
    screen: str
    body: str
    battery: str
    functions: str


# The best grade each answer still allows. "none" means the device has no screen or battery.
_CEILING: dict[str, dict[str, Grade]] = {
    "screen": {"flawless": "a", "light_marks": "b", "scratched": "c", "cracked": "d", "none": "a"},
    "body": {"flawless": "a", "light_marks": "b", "worn": "c", "damaged": "d"},
    "battery": {"good": "a", "fair": "b", "weak": "c", "unknown": "b", "none": "a"},
    "functions": {"all_work": "a", "minor_fault": "c", "major_fault": "d"},
}


def supported_grade(checks: Checks) -> Grade:
    """The best grade these answers support: the worst answer decides."""
    if not checks.powers_on:
        return "d"
    ceilings: list[Grade] = [
        _CEILING["screen"][checks.screen],
        _CEILING["body"][checks.body],
        _CEILING["battery"][checks.battery],
        _CEILING["functions"][checks.functions],
    ]
    return max(ceilings)  # letters sort from best to worst


def overstates(declared: str, checks: Checks) -> bool:
    """A seller may call a device worse than the answers say, never better."""
    return declared < supported_grade(checks)
