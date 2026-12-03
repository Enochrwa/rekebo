"""Development channel adapters (never enabled outside local/test — see Settings)."""

import sys

from app.core.channels import ChannelMessage, DeliveryResult


class ConsoleChannel:
    """Prints messages to stderr so a developer can read the OTP without any provider."""

    name = "console"

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        rendered = ", ".join(f"{k}={v}" for k, v in message.variables.items())
        sys.stderr.write(
            f"\n[console-channel] to={message.recipient} template={message.template_key} "
            f"lang={message.lang} {rendered}\n"
        )
        return DeliveryResult(accepted=True, provider_ref="console")


class MemoryChannel:
    """Captures messages for tests."""

    def __init__(self, name: str = "console") -> None:
        self.name = name
        self.sent: list[ChannelMessage] = []
        self.fail = False

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        if self.fail:
            return DeliveryResult(accepted=False, error_code="memory.fail")
        self.sent.append(message)
        return DeliveryResult(accepted=True, provider_ref=f"mem-{len(self.sent)}")

    def last_code(self) -> str:
        return self.sent[-1].variables["code"]
