"""Push adapters (S9-04). The Expo push service fans out to FCM (Android) and APNs (iOS).

Provider responses are reduced to a code: tokens and message bodies are never logged."""

from collections.abc import Sequence

import httpx
import structlog

from app.core.config import Settings
from app.core.push import DEVICE_GONE, PushGateway, PushMessage, PushReceipt

log = structlog.get_logger()
BATCH = 100


class ExpoPushGateway:
    def __init__(
        self,
        *,
        url: str,
        access_token: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._url = url
        self._token = access_token
        self._client = client

    @staticmethod
    def body(message: PushMessage) -> dict[str, object]:
        return {
            "to": message.token,
            "title": message.title,
            "body": message.body,
            "data": dict(message.data),
            "channelId": message.channel_id,
            "sound": "default",
            "priority": "high",
        }

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def send(self, messages: Sequence[PushMessage]) -> list[PushReceipt]:
        receipts: list[PushReceipt] = []
        for start in range(0, len(messages), BATCH):
            chunk = messages[start : start + BATCH]
            receipts.extend(await self._send_chunk(chunk))
        return receipts

    async def _send_chunk(self, chunk: Sequence[PushMessage]) -> list[PushReceipt]:
        try:
            payload = [self.body(m) for m in chunk]
            if self._client is not None:
                response = await self._client.post(self._url, json=payload, headers=self._headers())
            else:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.post(self._url, json=payload, headers=self._headers())
        except httpx.HTTPError as exc:
            log.warning("push_transport_failed", error=type(exc).__name__)
            return [PushReceipt(False, "transport") for _ in chunk]
        if response.status_code != 200:
            log.warning("push_provider_status", status=response.status_code)
            return [PushReceipt(False, f"http_{response.status_code}") for _ in chunk]
        try:
            tickets = response.json()["data"]
        except (ValueError, KeyError, TypeError):
            return [PushReceipt(False, "bad_response") for _ in chunk]
        if not isinstance(tickets, list) or len(tickets) != len(chunk):
            return [PushReceipt(False, "bad_response") for _ in chunk]
        out: list[PushReceipt] = []
        for ticket in tickets:
            if isinstance(ticket, dict) and ticket.get("status") == "ok":
                out.append(PushReceipt(True))
                continue
            details = ticket.get("details") if isinstance(ticket, dict) else None
            code = details.get("error") if isinstance(details, dict) else None
            out.append(PushReceipt(False, str(code) if code else "rejected"))
        return out


class MemoryPushGateway:
    """Captures pushes for tests and local development. `gone` marks tokens as dead."""

    def __init__(self) -> None:
        self.sent: list[PushMessage] = []
        self.gone: set[str] = set()
        self.fail = False

    async def send(self, messages: Sequence[PushMessage]) -> list[PushReceipt]:
        receipts: list[PushReceipt] = []
        for message in messages:
            if self.fail:
                receipts.append(PushReceipt(False, "transport"))
            elif message.token in self.gone:
                receipts.append(PushReceipt(False, DEVICE_GONE))
            else:
                self.sent.append(message)
                receipts.append(PushReceipt(True))
        return receipts


class NullPushGateway:
    """Used when push is switched off or in development without credentials: accepts and drops."""

    async def send(self, messages: Sequence[PushMessage]) -> list[PushReceipt]:
        log.info("push_dropped", count=len(messages))
        return [PushReceipt(True) for _ in messages]


def build_push_gateway(settings: Settings) -> PushGateway:
    if not settings.push_enabled or settings.is_dev:
        return NullPushGateway()
    return ExpoPushGateway(url=settings.expo_push_url, access_token=settings.expo_access_token)
