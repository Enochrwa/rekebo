"""Slug policy (ADR-0009). Shop URLs are printed on QR kits and cannot change, so the rules are
strict and enforced twice: here (friendly errors) and as a DB CHECK (the last line of defence).

A new top-level web route MUST be added to ROUTES in the same change (and a migration to refresh
the CHECK) — a test fails when the database and this module disagree.
"""

import re

SLUG_MIN, SLUG_MAX = 3, 32
SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

ROUTES = frozenset(
    [
        "about",
        "account",
        "admin",
        "agent",
        "api",
        "app",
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
BRANDS = frozenset(
    [
        "rekebo",
        "official",
        "admin-official",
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
        "bnr",
        "rura",
        "rdb",
    ]
)
ABUSIVE = frozenset(["scam", "fraud", "fake", "porn", "sex", "xxx", "nazi", "isis"])
RESERVED_PREFIXES = ("rekebo",)

ALL_RESERVED = frozenset(ROUTES | LOCALES | COUNTRIES | BRANDS | ABUSIVE)


def slug_problem(slug: str) -> str | None:
    """Return a machine code explaining why `slug` is unusable, or None if it is acceptable."""
    if not (SLUG_MIN <= len(slug) <= SLUG_MAX):
        return "slug.length"
    if not SLUG_RE.fullmatch(slug):
        return "slug.format"
    if slug.isdigit():
        return "slug.numeric"
    if slug in ALL_RESERVED or slug.startswith(RESERVED_PREFIXES):
        return "slug.reserved"
    return None


def normalise_slug(raw: str) -> str:
    return raw.strip().lower()
