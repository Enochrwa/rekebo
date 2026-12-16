"""Outbound message port (ADR-0006, api-design §5).

The `NotificationChannel` protocol is the ONE interface through which the platform sends
WhatsApp / SMS / push messages. Adapters live in `app/integrations/*` and are selected at
startup; domain code never imports a vendor SDK. Messages are template-based so that WhatsApp's
pre-approved-template rule is respected and message bodies are never stored (data-model:
notification_log keeps template key + variables hash only).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class ChannelMessage:
    recipient: str  # E.164 for phone channels
    template_key: str  # e.g. "auth.otp"
    variables: Mapping[str, str] = field(default_factory=dict)
    lang: str = "rw"
    # Free-form words instead of the template. Only for chat, and on WhatsApp only while the
    # recipient's 24-hour window is open. Never stored, never logged (`repr=False`).
    text: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class DeliveryResult:
    accepted: bool
    provider_ref: str | None = None
    error_code: str | None = None


@runtime_checkable
class NotificationChannel(Protocol):
    name: str

    async def send(self, message: ChannelMessage) -> DeliveryResult: ...


class UnknownChannelError(LookupError):
    pass


class ChannelRegistry:
    def __init__(self) -> None:
        self._channels: dict[str, NotificationChannel] = {}

    def register(self, channel: NotificationChannel) -> None:
        self._channels[channel.name] = channel

    def has(self, name: str) -> bool:
        return name in self._channels

    def get(self, name: str) -> NotificationChannel:
        try:
            return self._channels[name]
        except KeyError as exc:
            raise UnknownChannelError(name) from exc
