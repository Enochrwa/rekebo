"""Conversation rules with no database (Sprint 6B, ADR-0024)."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.public_code import normalise_public_code

# Built-in quick replies: the client shows its own translation for the key; the stored body is
# rendered in the thread's language so WhatsApp and SMS readers get words, not codes.
# `rw` is absent until the copywriter supplies it (repo convention) and falls back to English.
QUICK_REPLIES: dict[str, dict[str, dict[str, str]]] = {
    "shop": {
        "on_my_way": {"en": "I am on my way", "fr": "Je suis en route"},
        "part_tomorrow": {"en": "Part arrives tomorrow", "fr": "La pièce arrive demain"},
        "ready_today": {"en": "It will be ready today", "fr": "Ce sera prêt aujourd'hui"},
        "running_late": {
            "en": "It will take a bit longer than planned",
            "fr": "Ce sera un peu plus long que prévu",
        },
        "send_photo": {
            "en": "Please send a photo of the problem",
            "fr": "Envoyez une photo du problème, s'il vous plaît",
        },
    },
    "customer": {
        "on_my_way": {"en": "I am on my way", "fr": "Je suis en route"},
        "is_it_ready": {"en": "Is it ready?", "fr": "Est-ce prêt ?"},
        "how_long": {"en": "How long will it take?", "fr": "Combien de temps faudra-t-il ?"},
        "thank_you": {"en": "Thank you", "fr": "Merci"},
    },
}

# Fixed answers to a WhatsApp/SMS message we could not deliver. Never echo what was written.
BRIDGE_HINTS: dict[str, dict[str, str]] = {
    "ambiguous": {
        "en": "You have more than one Rekebo chat. Swipe to reply on the message you are "
        "answering, or start your text with its #code.",
        "fr": "Vous avez plusieurs discussions Rekebo. Répondez au message concerné, ou "
        "commencez par son #code.",
    },
    "unsupported": {
        "en": "Only text can be sent here. Open the link in our message to add a photo.",
        "fr": "Seul le texte est accepté ici. Ouvrez le lien de notre message pour une photo.",
    },
    "not_delivered": {
        "en": "Your message was not delivered: this chat is closed. Open Rekebo for details.",
        "fr": "Message non remis : cette discussion est fermée. Ouvrez Rekebo.",
    },
    "too_fast": {
        "en": "Your message was not delivered: too many messages. Please wait a little.",
        "fr": "Message non remis : trop de messages. Patientez un peu.",
    },
}

CODE_PREFIX = re.compile(r"^\s*#([0-9A-Za-z]{12})\b[\s:,.-]*")
# Invisible characters that can hide or reverse text (but not ZWJ/ZWNJ, which emoji need).
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u200b\u202a-\u202e\u2066-\u2069]")


def clean_body(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = _CONTROL.sub("", text.replace("\r\n", "\n"))
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned or None


def quick_reply_body(side: str, key: str, lang: str) -> str | None:
    bodies = QUICK_REPLIES.get(side, {}).get(key)
    return None if bodies is None else bodies.get(lang, bodies["en"])


def hint(kind: str, lang: str) -> str:
    return BRIDGE_HINTS[kind].get(lang, BRIDGE_HINTS[kind]["en"])


def split_code(text: str) -> tuple[str | None, str]:
    """`#K7QP2M9XR4TB see you` -> ("K7QP2M9XR4TB", "see you")."""
    match = CODE_PREFIX.match(text)
    code = normalise_public_code(match.group(1)) if match else None
    if match is None or code is None:
        return None, text
    return code, text[match.end() :]


@dataclass(frozen=True)
class ThreadFacts:
    """What decides whether a side may still write."""

    request_status: str
    recipient_status: str
    ticket_status: str | None = None
    ticket_closed_at: datetime | None = None  # collected or cancelled
    warranty_days: int = 0


FOLLOW_UP = timedelta(days=30)


def closed_reason(side: str, facts: ThreadFacts, now: datetime) -> str | None:
    """None = open. Otherwise why this side can no longer write.

    A shop that was not chosen, or that declined, cannot keep writing to the customer. After a
    repair ends the thread stays open for the warranty and thirty days more."""
    if facts.recipient_status == "declined" and side == "shop":
        return "declined"
    if facts.request_status in ("cancelled", "expired"):
        return "request_closed"
    if facts.request_status == "approved" and facts.recipient_status != "selected":
        return "not_chosen" if side == "shop" else None
    if facts.ticket_closed_at is not None:
        cover = timedelta(days=facts.warranty_days if facts.ticket_status == "collected" else 0)
        if now > facts.ticket_closed_at + cover + FOLLOW_UP:
            return "repair_finished"
    return None
