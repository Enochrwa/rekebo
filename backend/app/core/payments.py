"""Payment collection port (ADR-0013, ADR-0035).

`PaymentProvider` is the ONE interface through which the platform asks a payment service
provider to collect mobile money. Adapters live in `app/integrations/payments` and are chosen at
startup; domain code never imports a vendor SDK. The provider holds the money and the payer
approves on their own phone: Rekebo never sees a PIN, a wallet or a card.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, Protocol, runtime_checkable

ProviderState = Literal["pending", "succeeded", "failed"]


@dataclass(frozen=True, slots=True)
class CollectionRequest:
    reference: str  # ours; the provider echoes it in callbacks
    amount: int
    currency: str
    phone: str = field(repr=False)  # E.164; never stored whole, never logged
    description: str
    # S17: ask the provider to keep the money on hold until told to release or return it.
    hold: bool = False


@dataclass(frozen=True, slots=True)
class TransferRequest:
    """Move money the provider holds: `release` pays the shop, `refund` returns it to the payer.
    Providers must treat `reference` as an idempotency key: a resend never moves money twice."""

    reference: str
    kind: Literal["release", "refund"]
    collection_ref: str  # the provider's reference of the money being moved
    amount: int
    currency: str
    phone: str | None = field(default=None, repr=False)  # the payee, for a release
    # S18: part of a release the provider settles to the platform; the payee gets the rest.
    commission: int = 0


@dataclass(frozen=True, slots=True)
class CollectionResult:
    accepted: bool
    provider_ref: str | None = None
    failure_code: str | None = None  # why it was refused; see FAILURE_CODES


@dataclass(frozen=True, slots=True)
class ProviderStatus:
    state: ProviderState
    amount: int | None = None  # what was actually collected (required when succeeded)
    currency: str | None = None
    fee: int = 0  # the provider's charge, taken from what it settles to us
    failure_code: str | None = None


@dataclass(frozen=True, slots=True)
class ProviderEvent:
    """A verified callback, normalised. `event_id` is the provider's: used to drop repeats."""

    event_id: str
    reference: str
    provider_ref: str | None
    status: ProviderStatus


# Stable codes clients translate; anything else from a provider becomes "other".
FAILURE_CODES = ("insufficient_funds", "declined", "timeout", "unreachable", "other")


class ProviderUnavailable(Exception):
    """Network or provider fault: the outcome is UNKNOWN. Never treat it as a failed payment."""


class BadSignature(Exception):
    pass


class BadEvent(Exception):
    pass


@runtime_checkable
class PaymentProvider(Protocol):
    name: str

    async def collect(self, request: CollectionRequest) -> CollectionResult: ...

    async def transfer(self, request: TransferRequest) -> CollectionResult: ...

    async def status(self, *, reference: str, provider_ref: str | None) -> ProviderStatus: ...

    def parse_event(self, headers: Mapping[str, str], body: bytes) -> ProviderEvent:
        """Verify the signature, then normalise. Raises `BadSignature` or `BadEvent`."""
        ...
