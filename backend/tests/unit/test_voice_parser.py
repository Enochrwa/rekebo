"""Sauti parser: what is understood, and what is deliberately left for the customer."""

import pytest
from app.core.config import Settings
from app.modules.requests.service import faults_for
from app.modules.requests.service.faults import FAULTS as DEVICE_FAULTS
from app.modules.voice import service
from app.modules.voice.service.parser import CATEGORIES, FAULTS

DISTRICTS = ["Gasabo", "Kicukiro", "Nyarugenge", "Musanze"]
BY_CATEGORY = {slug: faults_for(slug) for slug in CATEGORIES}


def hear(text: str) -> service.Found:
    return service.parse(text, districts=DISTRICTS, faults_by_category=BY_CATEGORY)


@pytest.mark.parametrize(
    ("said", "category", "fault", "district", "urgency"),
    [
        (
            "Ekara ya telefone yanjye yamenetse, ndi i Gasabo, byihutirwa",
            "smartphones", "screen_broken", "Gasabo", "today",
        ),
        ("Mudasobwa yanjye iratinda cyane muri Kicukiro", "laptops", "slow", "Kicukiro", None),
        ("Firigo yanjye ntikonjesha, iki cyumweru", "fridges", "not_cooling", None, "this_week"),
        ("My phone screen is cracked, I'm in Musanze today", "smartphones", "screen_broken",
         "Musanze", "today"),
        ("La batterie de ma tablette, pas urgent", "tablets", "battery", None, "flexible"),
        ("Ma télévision n'a pas d'image à Nyarugenge", "televisions", "no_picture",
         "Nyarugenge", None),
        ("Telefone ya boutons yaguye mu mazi", "feature-phones", "water_damage", None, None),
        ("Imashini imesa iva amazi", "washing-machines", "leaking", None, None),
    ],
)  # fmt: skip
def test_understands(said, category, fault, district, urgency) -> None:  # type: ignore[no-untyped-def]
    assert hear(said) == service.Found(category, fault, district, urgency)


def test_two_devices_or_two_faults_are_left_to_the_customer() -> None:
    assert hear("telefone na mudasobwa byanze").category_slug is None
    assert hear("phone battery and camera").fault_code is None
    assert hear("Gasabo cyangwa Kicukiro").district is None


def test_a_fault_needs_its_device() -> None:
    assert hear("ntikonjesha").fault_code is None
    assert hear("my phone is not cooling").fault_code is None


def test_words_are_matched_whole() -> None:
    assert hear("I have a headphone").category_slug is None


def test_nothing_is_invented() -> None:
    assert hear("muraho neza") == service.Found(None, None, None, None)


def test_the_vocabulary_only_uses_known_codes() -> None:
    assert set(CATEGORIES) <= set(DEVICE_FAULTS)
    assert set(FAULTS) <= {f for faults in DEVICE_FAULTS.values() for f in faults}


def test_verdict_needs_enough_samples() -> None:
    assert service.judge(99, 100, 100, 10) == "collecting"
    assert service.judge(100, 80, 70, 8000) == "passing"
    assert service.judge(100, 79, 70, 8000) == "failing"


@pytest.mark.parametrize(
    "bad",
    [
        {"sauti_enabled": True},
        {"asr_provider": "http"},
        {"app_env": "production", "asr_provider": "sandbox"},
    ],
)
def test_unsafe_voice_settings_are_refused(bad) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(ValueError):
        Settings(**{"app_env": "test", **bad})
