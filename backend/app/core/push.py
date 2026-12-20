"""Outbound push port (Sprint 9, ADR-0027).

One interface for "tell this phone something happened". Adapters live in `app/integrations/push`.
A push never carries personal data: the words are generic and localised, and `data` holds the kind
and a route the app can open. Provider errors are reduced to a short code; tokens and bodies are
never logged."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

DEVICE_GONE = "DeviceNotRegistered"


@dataclass(frozen=True, slots=True)
class PushMessage:
    token: str = field(repr=False)
    title: str
    body: str
    data: Mapping[str, str]
    channel_id: str = "default"


@dataclass(frozen=True, slots=True)
class PushReceipt:
    accepted: bool
    # `DeviceNotRegistered` means the token is dead for good; anything else is a transient code.
    error_code: str | None = None


@runtime_checkable
class PushGateway(Protocol):
    async def send(self, messages: Sequence[PushMessage]) -> list[PushReceipt]:
        """One receipt per message, in order."""
        ...
