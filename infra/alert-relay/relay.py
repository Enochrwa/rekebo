#!/usr/bin/env python3
"""Turns Alertmanager webhooks into WhatsApp messages to the on-call phone (S27-06, H-25).

Standard library only, and deliberately not part of the API: it has to work when the API is down.
`POST /page` and `POST /ticket` take Alertmanager's webhook body. Anything that is not delivered
answers 502, so Alertmanager retries. Tokens, phone numbers and alert bodies are never logged.
"""

import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MAX_BODY = 256 * 1024
MAX_TEXT = 900
ROUTES = {"/page": "PAGE", "/ticket": "TICKET"}

Send = Callable[[str, str], None]


def render(severity: str, payload: Mapping[str, Any]) -> str:
    """One line: WhatsApp template parameters may not contain new lines."""
    alerts = [a for a in payload.get("alerts", []) if isinstance(a, Mapping)]
    firing = [a for a in alerts if a.get("status") == "firing"]
    state = "FIRING" if firing else "RESOLVED"
    parts = []
    for alert in firing or alerts:
        name = alert.get("labels", {}).get("alertname", "unknown")
        summary = alert.get("annotations", {}).get("summary", "")
        parts.append(f"{name}: {summary}" if summary else str(name))
    text = f"[{severity}] {state} " + " | ".join(dict.fromkeys(parts))
    text = " ".join(text.split())
    return text if len(text) <= MAX_TEXT else text[: MAX_TEXT - 1] + "…"


def whatsapp_sender(env: Mapping[str, str]) -> Send:
    base = env.get("WHATSAPP_API_BASE", "https://graph.facebook.com/v21.0").rstrip("/")
    url = f"{base}/{env['WHATSAPP_PHONE_NUMBER_ID']}/messages"
    token = env["WHATSAPP_ACCESS_TOKEN"]
    # A template reaches a phone at any time; free text only inside Meta's 24-hour window.
    template = env.get("ALERT_TEMPLATE_NAME", "")
    language = env.get("ALERT_TEMPLATE_LANGUAGE", "en")

    def send(phone: str, text: str) -> None:
        body: dict[str, Any] = {"messaging_product": "whatsapp", "to": phone.lstrip("+")}
        if template:
            body["type"] = "template"
            body["template"] = {
                "name": template,
                "language": {"code": language},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": text}]}],
            }
        else:
            body["type"] = "text"
            body["text"] = {"body": text, "preview_url": False}
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=10):
            pass

    return send


def deliver(text: str, phones: list[str], send: Send) -> int:
    """Number of phones reached. One failing number never stops the others."""
    reached = 0
    for index, phone in enumerate(phones):
        try:
            send(phone, text)
            reached += 1
        except urllib.error.HTTPError as error:
            print(f"delivery failed: recipient={index} http={error.code}", file=sys.stderr)
        except OSError:
            print(f"delivery failed: recipient={index} transport", file=sys.stderr)
    return reached


def make_handler(phones: list[str], send: Send) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def _answer(self, status: int) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self) -> None:
            self._answer(200 if self.path == "/health" else 404)

        def do_POST(self) -> None:
            severity = ROUTES.get(self.path)
            if severity is None:
                return self._answer(404)
            try:
                length = int(self.headers.get("Content-Length", ""))
                if not 0 < length <= MAX_BODY:
                    return self._answer(413)
                payload = json.loads(self.rfile.read(length))
                text = render(severity, payload)
            except (ValueError, AttributeError, TypeError):
                return self._answer(400)
            self._answer(204 if deliver(text, phones, send) else 502)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    return Handler


def main() -> None:
    env = os.environ
    phones = [p.strip() for p in env.get("ONCALL_PHONES", "").split(",") if p.strip()]
    missing = [k for k in ("WHATSAPP_PHONE_NUMBER_ID", "WHATSAPP_ACCESS_TOKEN") if not env.get(k)]
    if not phones or missing:
        sys.exit(f"set ONCALL_PHONES {' '.join(missing)}".strip())
    server = ThreadingHTTPServer(
        ("0.0.0.0", int(env.get("PORT", "8080"))), make_handler(phones, whatsapp_sender(env))
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
