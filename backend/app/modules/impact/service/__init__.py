"""Impact Ledger v0 (S12-05, ADR-0031).

An ESTIMATE of e-waste kept in use: each device with at least one verified repair counts once,
at a typical mass for its kind. Computed on read from the Passport, so there is no second ledger
to drift. Change a factor -> change METHOD_VERSION, and say so in the ADR.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

METHOD_VERSION = "v0-2026-12"
# Typical whole-device mass in grams. Deliberately conservative and unsourced by any
# manufacturer: every figure built from them is labelled Estimated.
MASS_GRAMS: dict[str, int] = {
    "smartphones": 180,
    "feature-phones": 90,
    "tablets": 450,
    "laptops": 1800,
    "desktops": 7000,
    "televisions": 9000,
}
DEFAULT_GRAMS = 200
# Below this many devices a public total would describe identifiable people.
PUBLIC_MINIMUM = 10


@dataclass(frozen=True)
class Estimate:
    devices: int
    grams: int


def estimate(repaired: Iterable[tuple[UUID, str]]) -> Estimate:
    """`repaired` = (device id, category slug); repeated devices count once."""
    unique = dict(repaired)
    return Estimate(len(unique), sum(MASS_GRAMS.get(s, DEFAULT_GRAMS) for s in unique.values()))


def public_estimate(repaired: Iterable[tuple[UUID, str]]) -> Estimate | None:
    result = estimate(repaired)
    return result if result.devices >= PUBLIC_MINIMUM else None
