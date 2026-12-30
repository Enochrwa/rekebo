"""Any service with an OpenAI-style `POST .../audio/transcriptions` endpoint, hosted or
self-hosted (a Kinyarwanda Whisper fine-tune behind a small server fits this shape)."""

import httpx

from app.core.speech import AUDIO_TYPES, AsrError, Transcript


class HttpAsr:
    name = "http"

    def __init__(
        self,
        *,
        url: str,
        api_key: str | None,
        model: str,
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url = url
        self._key = api_key
        self._model = model
        self._timeout = timeout
        self._transport = transport

    async def transcribe(self, audio: bytes, *, content_type: str, language: str) -> Transcript:
        headers = {"Authorization": f"Bearer {self._key}"} if self._key else {}
        # A neutral filename: nothing about the person goes to the provider but the sound.
        files = {"file": (f"clip.{AUDIO_TYPES.get(content_type, 'bin')}", audio, content_type)}
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as c:
                response = await c.post(
                    self._url,
                    headers=headers,
                    files=files,
                    data={"model": self._model, "language": language},
                )
            response.raise_for_status()
            text = response.json()["text"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            raise AsrError(type(exc).__name__) from exc
        if not isinstance(text, str):
            raise AsrError("bad_response")
        return Transcript(text.strip())
