"""SMS adapter for Africa's Talking (S4-01; shortlisted in the S1-05 memo). Use the sandbox by
setting `SMS_USERNAME=sandbox` and the sandbox base URL."""

import httpx

from app.core.channels import ChannelMessage, DeliveryResult
from app.core.message_templates import render

ACCEPTED_STATUS_CODES = (100, 101, 102)  # processed, sent, queued


class AfricasTalkingChannel:
    name = "sms"

    def __init__(
        self,
        *,
        username: str,
        api_key: str,
        api_base: str,
        sender_id: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._username = username
        self._api_key = api_key
        self._url = f"{api_base.rstrip('/')}/version1/messaging"
        self._sender_id = sender_id
        self._client = client

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        data = {
            "username": self._username,
            "to": message.recipient,
            "message": message.text
            or render(message.template_key, message.lang, message.variables),
        }
        if self._sender_id:
            data["from"] = self._sender_id
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.post(
                self._url,
                data=data,
                headers={"apiKey": self._api_key, "Accept": "application/json"},
            )
            if response.status_code >= 300:
                return DeliveryResult(accepted=False, error_code=f"http.{response.status_code}")
            recipient = response.json()["SMSMessageData"]["Recipients"][0]
            if int(recipient["statusCode"]) not in ACCEPTED_STATUS_CODES:
                return DeliveryResult(accepted=False, error_code=f"at.{recipient['statusCode']}")
            return DeliveryResult(accepted=True, provider_ref=str(recipient["messageId"]))
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            return DeliveryResult(accepted=False, error_code="transport")
        finally:
            if self._client is None:
                await client.aclose()
