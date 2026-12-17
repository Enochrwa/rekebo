"""WhatsApp Cloud API adapter (S4-01). Point it at Meta's test number for sandbox use.

Proactive messages use approved templates only; free-form text is used
for chat inside the 24-hour window. Provider responses are reduced to a code: bodies and phone
numbers are never logged."""

import httpx

from app.core.channels import ChannelMessage, DeliveryResult
from app.core.message_templates import TEMPLATES, body_language, ordered_params


class WhatsAppCloudChannel:
    name = "whatsapp"

    def __init__(
        self,
        *,
        access_token: str,
        phone_number_id: str,
        api_base: str,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._token = access_token
        self._url = f"{api_base.rstrip('/')}/{phone_number_id}/messages"
        self._client = client

    def payload(self, message: ChannelMessage) -> dict[str, object]:
        if message.text is not None:
            return {
                "messaging_product": "whatsapp",
                "to": message.recipient.lstrip("+"),
                "type": "text",
                "text": {"body": message.text, "preview_url": False},
            }
        template = TEMPLATES[message.template_key]
        params = ordered_params(message.template_key, message.variables)
        components: list[dict[str, object]] = [
            {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
        ]
        if template.category == "authentication":
            # Meta fixes auth bodies: only the code, repeated on the copy-code button.
            code = message.variables["code"]
            components = [
                {"type": "body", "parameters": [{"type": "text", "text": code}]},
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": code}],
                },
            ]
        return {
            "messaging_product": "whatsapp",
            "to": message.recipient.lstrip("+"),
            "type": "template",
            "template": {
                "name": template.whatsapp_name,
                "language": {"code": body_language(message.template_key, message.lang)},
                "components": components,
            },
        }

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.post(
                self._url,
                json=self.payload(message),
                headers={"Authorization": f"Bearer {self._token}"},
            )
            if response.status_code >= 300:
                return DeliveryResult(accepted=False, error_code=f"http.{response.status_code}")
            ref = response.json()["messages"][0]["id"]
            return DeliveryResult(accepted=True, provider_ref=str(ref))
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            return DeliveryResult(accepted=False, error_code="transport")
        finally:
            if self._client is None:
                await client.aclose()
