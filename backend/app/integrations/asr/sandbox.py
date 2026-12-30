"""Local and test stand-in: no speech recognition happens here."""

from app.core.speech import Transcript

MARKER = b"SAUTI-TEST:"
SAMPLE = "Ekara ya telefone yanjye yamenetse, ndi i Gasabo, byihutirwa"


class SandboxAsr:
    name = "sandbox"

    async def transcribe(self, audio: bytes, *, content_type: str, language: str) -> Transcript:
        """Bytes starting with the marker are "heard" as the text after it; anything else
        is heard as a fixed sample sentence, so the flow can be tried in a browser."""
        if audio.startswith(MARKER):
            return Transcript(audio[len(MARKER) :].decode("utf-8", "replace").strip())
        return Transcript(SAMPLE)
