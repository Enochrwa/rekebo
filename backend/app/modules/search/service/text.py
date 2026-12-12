"""Pure text helpers for search. No database, no I/O — unit-tested in isolation."""

import re
import unicodedata

MAX_TOKENS = 6
# curly apostrophes written as escapes so they are visible in review
_SPECIAL = str.maketrans(
    {"\u00df": "ss", "\u0153": "oe", "\u00e6": "ae", "\u2019": "'", "\u2018": "'", "\u02bc": "'"}
)
_TOKEN = re.compile(r"[a-z0-9]+")


def normalize(text: str) -> str:
    """lower-case, accents removed (é→e, ç→c). Same intent as the SQL `rk_unaccent`, applied to
    queries before they reach the database so index text and query text always agree."""
    decomposed = unicodedata.normalize("NFKD", text.translate(_SPECIAL))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def tokenize(text: str, *, limit: int = MAX_TOKENS) -> list[str]:
    """Distinct search words in order. One-letter words are noise except digits ('5' in a model)."""
    seen: dict[str, None] = {}
    for tok in _TOKEN.findall(normalize(text)):
        if len(tok) >= 2 or tok.isdigit():
            seen.setdefault(tok)
    return list(seen)[:limit]


def build_search_text(*parts: str | None) -> str:
    """The indexed blob: normalised, single-spaced, de-duplicated words keep order."""
    words: dict[str, None] = {}
    for part in parts:
        if part:
            for tok in _TOKEN.findall(normalize(part)):
                words.setdefault(tok)
    return " ".join(words)
