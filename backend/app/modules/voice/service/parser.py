"""Kinyarwanda / English / French words → request fields. Deterministic on purpose: it can be
read, tested and corrected by a person, and it never invents a value. Anything missing or
ambiguous is left empty for the customer to choose.

The Kinyarwanda vocabulary is a first draft and needs a native speaker's review (H-98)."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass


def normalise(text: str) -> str:
    """Lower case, no accents, apostrophes and punctuation as spaces, padded for word matching."""
    flat = unicodedata.normalize("NFKD", text.lower())
    flat = "".join(c for c in flat if not unicodedata.combining(c))
    return f" {' '.join(re.findall(r'[a-z0-9]+', flat))} "


# Longer phrases win over shorter ones, so "telefone ya boutons" is not also a smartphone.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "feature-phones": ("feature phone", "button phone", "telefone ya boutons", "telefone ya buto"),
    "smartphones": (
        "smartphone",
        "smart phone",
        "phone",
        "iphone",
        "telefone",
        "telefoni",
        "terefone",
        "telephone",
        "portable",
    ),
    "tablets": ("tablet", "tablette", "tableti", "ipad"),
    "laptops": ("laptop", "mudasobwa", "computer", "ordinateur", "ordinateur portable"),
    "desktops": ("desktop", "ordinateur de bureau", "mudasobwa yo ku meza"),
    "printers": ("printer", "imprimante", "imashini isohora impapuro"),
    "televisions": ("television", "tv", "televiziyo", "tereviziyo", "televiseur"),
    "decoders": ("decoder", "dekoderi", "decodeur"),
    "speakers": ("speaker", "speakers", "baffle", "haut parleur", "radiyo", "radio"),
    "fridges": ("fridge", "refrigerator", "firigo", "frigo", "refrigerateur"),
    "washing-machines": ("washing machine", "machine a laver", "imashini imesa"),
    "cookers": ("cooker", "stove", "cuisiniere", "ishyiga"),
    "water-heaters": ("water heater", "chauffe eau"),
    "solar-panels": ("solar panel", "solar panels", "panneau solaire", "imirasire y izuba"),
    "inverters": ("inverter", "onduleur"),
    "solar-lights": ("solar light", "lampe solaire", "itara ry izuba"),
}

FAULTS: dict[str, tuple[str, ...]] = {
    "screen_broken": (
        "screen broken",
        "broken screen",
        "cracked screen",
        "screen cracked",
        "screen is broken",
        "screen is cracked",
        "ecran casse",
        "ecran est casse",
        "ecran fissure",
        "ekara yamenetse",
        "ecran yamenetse",
        "ikirahure cyamenetse",
        "yamenetse ekara",
    ),
    "battery": ("battery", "batterie", "batiri", "bateri", "bateli"),
    "charging": (
        "not charging",
        "does not charge",
        "won t charge",
        "charging port",
        "ne charge pas",
        "ntishariza",
        "ntijyamo umuriro",
        "ntiyinjiza umuriro",
    ),
    "water_damage": (
        "water damage",
        "fell in water",
        "dropped in water",
        "tombe dans l eau",
        "yaguye mu mazi",
        "yaguyemo amazi",
        "yinjiyemo amazi",
    ),
    "software": ("software", "logiciel", "porogaramu", "system update"),
    "camera": ("camera", "kamera"),
    "sound": ("no sound from the phone", "microphone", "mikoro", "ijwi ntirisohoka"),
    "no_sound": ("no sound", "pas de son", "nta jwi", "ntivuga"),
    "no_power": (
        "won t turn on",
        "will not turn on",
        "does not turn on",
        "doesn t turn on",
        "no power",
        "ne s allume pas",
        "ntiyaka",
        "ntiyaaka",
        "ntiyatsa",
        "yanze kwaka",
    ),
    "keyboard": ("keyboard", "clavier"),
    "slow": ("slow", "lent", "lente", "iratinda", "iragenda buhoro"),
    "overheating": ("overheating", "overheats", "too hot", "surchauffe", "irashyuha cyane"),
    "not_cooling": ("not cooling", "ne refroidit pas", "ntikonjesha"),
    "not_heating": ("not heating", "ne chauffe pas", "ntishyushya"),
    "noise": ("noise", "noisy", "bruit", "urusaku", "irasakuza"),
    "leaking": ("leaking", "leak", "fuite", "iva amazi", "iratemba"),
    "not_spinning": ("not spinning", "ne tourne pas", "ntizunguruka"),
    "paper_jam": ("paper jam", "bourrage"),
    "print_quality": ("print quality", "faded print", "impression pale"),
    "no_picture": ("no picture", "pas d image", "nta mashusho", "nta shusho"),
    "no_signal": ("no signal", "pas de signal", "nta signal"),
    "installation": ("installation", "install", "installer", "gushyiraho"),
    "low_output": ("low output", "faible production", "ntitanga umuriro uhagije"),
}

URGENCY: dict[str, tuple[str, ...]] = {
    "today": (
        "today",
        "urgent",
        "urgently",
        "aujourd hui",
        "uyu munsi",
        "none aha",
        "byihutirwa",
        "vuba cyane",
    ),
    "this_week": ("this week", "cette semaine", "iki cyumweru"),
    "flexible": ("no rush", "whenever", "pas presse", "nta kibazo cy igihe", "igihe icyo ari cyo"),
}

# "it is not urgent", "si urgent", "ntibyihutirwa"
NOT_URGENT = ("not urgent", "pas urgent", "ntibyihutirwa", "si byihutirwa")


@dataclass(frozen=True)
class Found:
    category_slug: str | None
    fault_code: str | None
    district: str | None
    urgency: str | None


def _hits(text: str, table: dict[str, tuple[str, ...]]) -> list[str]:
    """Which keys are named. The longest phrases are matched first and then blanked out."""
    phrases = sorted(
        ((normalise(p), key) for key, ps in table.items() for p in ps),
        key=lambda pair: -len(pair[0]),
    )
    found: list[str] = []
    for phrase, key in phrases:
        if phrase in text:
            text = text.replace(phrase, " | ")
            if key not in found:
                found.append(key)
    return found


def _one(values: list[str]) -> str | None:
    return values[0] if len(values) == 1 else None


def parse(
    transcript: str,
    *,
    districts: Iterable[str],
    faults_by_category: dict[str, tuple[str, ...]],
) -> Found:
    text = normalise(transcript)
    category = _one(_hits(text, CATEGORIES))
    faults = _hits(text, FAULTS)
    # A fault only means something for the device it belongs to.
    allowed = faults_by_category.get(category, ()) if category else ()
    faults = [f for f in faults if f in allowed]
    # A broken screen is often said in parts: "ekara ya telefone yanjye yamenetse".
    if category and not faults and "screen_broken" in faults_by_category.get(category, ()):
        words = set(text.split())
        if words & {"screen", "ecran", "ekara", "ikirahure"} and words & {
            "broken",
            "cracked",
            "casse",
            "fissure",
            "yamenetse",
            "cyamenetse",
        }:
            faults = ["screen_broken"]
    urgency = _one(_hits(text, URGENCY))
    if any(normalise(p) in text for p in NOT_URGENT):
        urgency = "flexible"
    named = [d for d in districts if normalise(d) in text]
    return Found(category, _one(faults), _one(named), urgency)
