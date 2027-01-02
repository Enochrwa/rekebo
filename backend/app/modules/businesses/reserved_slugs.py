"""Slug policy (ADR-0009, ADR-0018 + ADR-0019). Shop URLs are printed on QR kits, so the rules are
strict and layered:

1. **Structure** (this module): 3-32 chars, a-z 0-9 and single hyphens, not all digits.
2. **Hard-reserved names** (this module, mirrored as a DB CHECK): routes, locales and country names.
   A collision with a route breaks routing, so these can never depend on admin-editable data.
   A new top-level web route MUST be added to ROUTES in the same change (+ a migration to refresh
   the CHECK) — a test fails when the database and this module disagree.
3. **Terms** (table `reserved_slug_terms`, editable by admins without a deploy): brands, regulators,
   trust-badge words and abusive words, each with a match mode. Matching is done on a *normalised*
   slug so `ver1fied`, `v-e-r-i-f-i-e-d` and `verified` are the same word.
"""

import re
from dataclasses import dataclass

SLUG_MIN, SLUG_MAX = 3, 32
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

ROUTES = frozenset(
    [
        "about",
        "cheki",
        "notifications",
        "stop",
        "track",
        "me",
        "account",
        "admin",
        "agent",
        "api",
        "app",
        "arrivals",
        "assets",
        "auth",
        "billing",
        "blog",
        "careers",
        "cart",
        "cdn",
        "checkout",
        "contact",
        "dashboard",
        "dev",
        "developers",
        "docs",
        "download",
        "downloads",
        "email",
        "faq",
        "favicon",
        "feed",
        "files",
        "find",
        "fleet",
        "ftp",
        "health",
        "help",
        "home",
        "images",
        "img",
        "index",
        "jobs",
        "legal",
        "login",
        "logout",
        "manifest",
        "marketplace",
        "media",
        "metrics",
        "news",
        "offline",
        "pay",
        "payments",
        "press",
        "pricing",
        "plans",
        "privacy",
        "public",
        "ready",
        "register",
        "robots",
        "search",
        "settings",
        "shop",
        "shops",
        "signin",
        "signup",
        "sitemap",
        "staging",
        "static",
        "stories",
        "status",
        "store",
        "support",
        "team",
        "terms",
        "test",
        "uploads",
        "verify",
        "well-known",
        "www",
        "passport",
        "device",
        "devices",
        "qr",
        "quote",
        "quotes",
        "request",
        "requests",
        "ticket",
        "tickets",
        "review",
        "reviews",
        "parts",
        "inspect",
        "inspections",
        "fleet",
        "impact",
        "security",
        "tiles",
    ]
)
LOCALES = frozenset(
    [
        "rw",
        "en",
        "fr",
        "sw",
        "kin",
        "eng",
        "fra",
        "swa",
        "kinyarwanda",
        "english",
        "french",
        "swahili",
    ]
)
COUNTRIES = frozenset(
    [
        "rwanda",
        "uganda",
        "kenya",
        "tanzania",
        "burundi",
        "congo",
        "drc",
        "ug",
        "ke",
        "tz",
        "bi",
        "rwa",
        "uga",
        "ken",
        "tza",
        "bdi",
        "kigali",
    ]
)
HARD_RESERVED = frozenset(ROUTES | LOCALES | COUNTRIES)
RESERVED_PREFIXES = ("rekebo",)

# Kept for callers/tests that mean "everything that is a fixed reserved name".
ALL_RESERVED = HARD_RESERVED

MATCH_MODES = ("exact", "prefix", "contains")
CATEGORIES = ("brand", "government", "trust_badge", "abusive", "other")

# Starter content for `reserved_slug_terms` (seeded by migration 0004; edit the TABLE afterwards).
# The abusive list is deliberately minimal: it must be replaced by a reviewed multi-language list
# (English / French / Kinyarwanda) from a native speaker — see the Sprint 2 follow-up report.
STARTER_TERMS: tuple[tuple[str, str, str], ...] = (
    # Words that would fake Rekebo's own truth labels / trust tiers anywhere in the address.
    *(
        (w, "contains", "trust_badge")
        for w in ("verified", "trusted", "official", "certified", "rekebo")
    ),
    # Regulators / government: exact and prefix ("police-kigali" must not look like the police).
    *(
        (w, m, "government")
        for w in (
            "rura",
            "rdb",
            "bnr",
            "rnp",
            "police",
            "minict",
            "irembo",
            "gov",
            "government",
            "ministry",
        )
        for m in ("exact", "prefix")
    ),
    # Third-party brands: exact only, so authorised dealers can use "mtn-kigali-dealer".
    *(
        (w, "exact", "brand")
        for w in [
            "mtn",
            "airtel",
            "tigo",
            "bk",
            "equity",
            "momo",
            "mobicash",
            "whatsapp",
            "facebook",
            "google",
            "apple",
            "samsung",
            "tecno",
            "infinix",
            "itel",
            "huawei",
            "xiaomi",
            "oppo",
            "vivo",
            "nokia",
        ]
    ),
    *(
        (w, "exact", "abusive")
        for w in ("scam", "fraud", "fake", "porn", "sex", "xxx", "nazi", "isis")
    ),
)

_LEET = str.maketrans(
    {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"}
)


@dataclass(frozen=True)
class Term:
    term: str
    match: str


def normalise_for_match(slug: str) -> str:
    """`Ver1-fied` → `verified`: lowercase, leet digits → letters, hyphens removed."""
    return slug.lower().translate(_LEET).replace("-", "")


def terms_problem(slug: str, terms: list[Term]) -> str | None:
    """`slug.reserved` if any admin-managed term matches, else None."""
    flat = normalise_for_match(slug)
    for t in terms:
        needle = normalise_for_match(t.term)
        if t.match == "exact" and (slug == t.term or flat == needle):
            return "slug.reserved"
        if t.match == "prefix" and (slug.startswith(t.term) or flat.startswith(needle)):
            return "slug.reserved"
        if t.match == "contains" and needle in flat:
            return "slug.reserved"
    return None


def slug_problem(slug: str) -> str | None:
    """Structural + hard-reserved problems (no database needed)."""
    if not (SLUG_MIN <= len(slug) <= SLUG_MAX):
        return "slug.length"
    if not SLUG_RE.fullmatch(slug):
        return "slug.format"
    if slug.isdigit():
        return "slug.numeric"
    if slug in HARD_RESERVED or slug.startswith(RESERVED_PREFIXES):
        return "slug.reserved"
    return None


def normalise_slug(raw: str) -> str:
    return raw.strip().lower()
