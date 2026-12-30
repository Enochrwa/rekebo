"""The speech-to-text port (Sauti, S24, ADR-0044). Adapters live in `app.integrations.asr`."""

from dataclasses import dataclass
from typing import Protocol

# What browsers' MediaRecorder and Android's recorder actually produce.
AUDIO_TYPES: dict[str, str] = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/aac": "aac",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/3gpp": "3gp",
}


class AsrError(Exception):
    """The provider could not be reached or answered with something unusable."""


@dataclass(frozen=True)
class Transcript:
    text: str


class AsrProvider(Protocol):
    name: str

    async def transcribe(self, audio: bytes, *, content_type: str, language: str) -> Transcript:
        """Turn one short recording into text. Implementations keep no copy of the audio."""
        ...
