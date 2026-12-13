"""Fault chips per device category. Codes only: labels live in packages/i18n."""

PHONE = (
    "screen_broken",
    "battery",
    "charging",
    "water_damage",
    "software",
    "camera",
    "sound",
    "no_power",
)
COMPUTER = ("screen_broken", "keyboard", "battery", "no_power", "slow", "overheating", "software")
COOLING = ("not_cooling", "noise", "leaking", "no_power")

FAULTS: dict[str, tuple[str, ...]] = {
    "smartphones": PHONE,
    "feature-phones": ("screen_broken", "battery", "charging", "water_damage", "no_power"),
    "tablets": PHONE,
    "laptops": COMPUTER,
    "desktops": ("no_power", "slow", "overheating", "software"),
    "printers": ("paper_jam", "print_quality", "no_power"),
    "televisions": ("no_picture", "no_sound", "screen_broken", "no_power"),
    "decoders": ("no_signal", "installation", "no_power"),
    "speakers": ("no_sound", "noise", "no_power"),
    "fridges": COOLING,
    "washing-machines": ("not_spinning", "leaking", "noise", "no_power"),
    "cookers": ("not_heating", "no_power"),
    "water-heaters": ("not_heating", "leaking", "no_power"),
    "solar-panels": ("installation", "low_output"),
    "inverters": ("battery", "no_power"),
    "solar-lights": ("battery", "no_power"),
}


def faults_for(category_slug: str) -> tuple[str, ...]:
    return (*FAULTS.get(category_slug, ()), "other")
