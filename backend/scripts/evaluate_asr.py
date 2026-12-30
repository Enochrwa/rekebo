"""Score a speech provider on real recordings (the Sauti spike, ADR-0044).

    uv run python scripts/evaluate_asr.py clips/manifest.csv

`manifest.csv` has the header `file,language,text` and, optionally, `category,fault,district,urgency`
for what the parser should find. Paths are relative to the manifest. The provider comes from the
usual ASR_* settings. Recordings of real people need their consent and must stay out of git."""

import asyncio
import csv
import mimetypes
import sys
from pathlib import Path

from app.core.config import get_settings
from app.core.speech import AsrError, AsrProvider
from app.integrations.asr import build_asr_provider
from app.modules.requests.service.faults import FAULTS, faults_for
from app.modules.voice.service.parser import normalise, parse

FIELDS = ("category", "fault", "district", "urgency")
TYPES = {".webm": "audio/webm", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".wav": "audio/wav"}


def word_errors(expected: str, heard: str) -> tuple[int, int]:
    """(edits, words in the reference): word error rate is their ratio."""
    want, got = normalise(expected).split(), normalise(heard).split()
    row = list(range(len(got) + 1))
    for i, w in enumerate(want, 1):
        previous, row[0] = row[0], i
        for j, g in enumerate(got, 1):
            previous, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, previous + (w != g))
    return row[-1], len(want)


async def score(manifest: Path, provider: AsrProvider) -> dict[str, float | int]:
    edits = words = clips = failed = 0
    right = dict.fromkeys(FIELDS, 0)
    asked = dict.fromkeys(FIELDS, 0)
    by_category = {slug: faults_for(slug) for slug in FAULTS}
    with manifest.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            path = manifest.parent / row["file"]
            kind = TYPES.get(path.suffix) or mimetypes.guess_type(path.name)[0] or "audio/wav"
            clips += 1
            try:
                heard = (
                    await provider.transcribe(
                        path.read_bytes(), content_type=kind, language=row["language"]
                    )
                ).text
            except AsrError:
                failed += 1
                heard = ""
            e, n = word_errors(row["text"], heard)
            edits, words = edits + e, words + n
            district = (row.get("district") or "").strip()
            found = parse(
                heard, districts=[district] if district else [], faults_by_category=by_category
            )
            got = (found.category_slug, found.fault_code, found.district, found.urgency)
            for field, value in zip(FIELDS, got, strict=True):
                want = (row.get(field) or "").strip()
                if want:
                    asked[field] += 1
                    right[field] += value == want
    result: dict[str, float | int] = {
        "clips": clips,
        "failed": failed,
        "word_error_rate": round(edits / words, 3) if words else 0.0,
    }
    result.update({f"{f}_accuracy": round(right[f] / asked[f], 3) for f in FIELDS if asked[f]})
    return result


def main() -> int:
    provider = build_asr_provider(get_settings())
    if len(sys.argv) != 2 or provider is None:
        print("usage: evaluate_asr.py manifest.csv (with ASR_PROVIDER configured)")
        return 2
    for key, value in asyncio.run(score(Path(sys.argv[1]), provider)).items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
