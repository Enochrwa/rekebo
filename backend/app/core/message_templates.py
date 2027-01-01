"""Outbound message catalogue (S4-01).

Code, not a table: every change is reviewed in a PR and must stay in step with the templates
approved in Meta Business Manager (ADR-0021). `params` fixes the positional order WhatsApp
needs; SMS renders the same text. Never put names, phone numbers or free text written by a
person into a variable: variables travel to providers abroad (security-and-privacy §4).

Kinyarwanda follows the repo convention: English copies tagged `[rw-todo]` are NOT shipped to
providers; `render` falls back to English until the copywriter supplies the text.
"""

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class MessageTemplate:
    key: str
    whatsapp_name: str
    params: tuple[str, ...]
    bodies: Mapping[str, str]
    category: str = "utility"  # 'authentication' | 'utility' | 'marketing'
    topic: str | None = None  # preference switch; None = cannot be switched off (auth)


TEMPLATES: dict[str, MessageTemplate] = {
    t.key: t
    for t in (
        # S29-04. A promotion names its sender, says why this number gets it, and offers a free
        # stop in at least two languages (RURA 001/R/STD-CMR/RURA/018, articles 7, 9 and 10).
        MessageTemplate(
            "promo.offer",
            "rekebo_shop_offer",
            ("shop", "link", "stop_link"),
            {
                "en": "Offer from {shop} on Rekebo: {link} You get this because you follow this "
                "shop and agreed to offers. Free stop: reply STOP (Kinyarwanda: HAGARIKA) or open "
                "{stop_link}",
                "fr": "Offre de {shop} sur Rekebo : {link} Vous la recevez car vous suivez cet "
                "atelier et avez accepté les offres. Arrêt gratuit : répondez STOP (kinyarwanda : "
                "HAGARIKA) ou ouvrez {stop_link}",
            },
            category="marketing",
        ),
        # Article 12: confirm that the stop was recorded.
        MessageTemplate(
            "promo.stopped",
            "rekebo_offers_stopped",
            ("link",),
            {
                "en": "Rekebo: you will get no more offers from shops. Repair updates are not "
                "affected by this choice. Change your mind: {link}",
                "fr": "Rekebo : vous ne recevrez plus d'offres des ateliers. Ce choix ne change "
                "pas les nouvelles de vos réparations. Changer d'avis : {link}",
            },
        ),
        MessageTemplate(
            "auth.otp",
            "rekebo_otp",
            ("code", "ttl_minutes"),
            {
                "en": "{code} is your Rekebo code. It expires in {ttl_minutes} minutes.",
                "fr": "{code} est votre code Rekebo. Il expire dans {ttl_minutes} minutes.",
            },
            category="authentication",
        ),
        MessageTemplate(
            "request.new_for_shop",
            "rekebo_new_request",
            ("item", "district", "link", "stop_link"),
            {
                "en": "New repair request: {item} in {district}. See it: {link} Stop: {stop_link}",
                "fr": "Nouvelle demande : {item} à {district}. Voir : {link} Stop : {stop_link}",
            },
            topic="new_requests",
        ),
        MessageTemplate(
            "request.received",
            "rekebo_request_sent",
            ("count", "link", "stop_link"),
            {
                "en": "Your request was sent to {count} nearby shop(s). Follow it: {link} "
                "Stop: {stop_link}",
                "fr": "Votre demande a été envoyée à {count} atelier(s). Suivi : {link} "
                "Stop : {stop_link}",
            },
            topic="request_updates",
        ),
        MessageTemplate(
            "request.unmatched",
            "rekebo_request_unmatched",
            ("link", "stop_link"),
            {
                "en": "No shop near you can take this request yet. Details: {link} "
                "Stop: {stop_link}",
                "fr": "Aucun atelier proche ne peut encore la prendre. Détails : {link} "
                "Stop : {stop_link}",
            },
            topic="request_updates",
        ),
        MessageTemplate(
            "request.shop_interested",
            "rekebo_shop_interested",
            ("shop", "link", "stop_link"),
            {
                "en": "{shop} can help with your request. See: {link} Stop: {stop_link}",
                "fr": "{shop} peut vous aider. Voir : {link} Stop : {stop_link}",
            },
            topic="request_updates",
        ),
        MessageTemplate(
            "quote.received",
            "rekebo_quote_received",
            ("shop", "amount", "link", "stop_link"),
            {
                "en": "{shop} sent you a quote: RWF {amount}. Compare and approve: {link} "
                "Stop: {stop_link}",
                "fr": "{shop} vous a envoyé un devis : {amount} RWF. Comparer et approuver : "
                "{link} Stop : {stop_link}",
            },
            topic="quote_updates",
        ),
        MessageTemplate(
            "quote.approved_for_shop",
            "rekebo_quote_approved_shop",
            ("item", "link", "stop_link"),
            {
                "en": "A customer approved your quote for {item}. Open it: {link} "
                "Stop: {stop_link}",
                "fr": "Un client a approuvé votre devis pour {item}. Ouvrir : {link} "
                "Stop : {stop_link}",
            },
            topic="quote_updates",
        ),
        MessageTemplate(
            "quote.approved_for_customer",
            "rekebo_quote_approved_customer",
            ("shop", "amount", "link", "stop_link"),
            {
                "en": "You approved {shop}'s quote of RWF {amount}. Keep this link: {link} "
                "Stop: {stop_link}",
                "fr": "Vous avez approuvé le devis de {shop} : {amount} RWF. Gardez ce lien : "
                "{link} Stop : {stop_link}",
            },
            topic="quote_updates",
        ),
        MessageTemplate(
            "ticket.received",
            "rekebo_ticket_received",
            ("shop", "link", "stop_link"),
            {
                "en": "{shop} has your phone and started. Follow the repair: {link} "
                "Stop: {stop_link}",
                "fr": "{shop} a votre téléphone et a commencé. Suivi : {link} Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "ticket.parts_ordered",
            "rekebo_ticket_parts",
            ("shop", "link", "stop_link"),
            {
                "en": "{shop} is waiting for a part for your phone. Details: {link} "
                "Stop: {stop_link}",
                "fr": "{shop} attend une pièce pour votre téléphone. Détails : {link} "
                "Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "ticket.ready",
            "rekebo_ticket_ready",
            ("shop", "link", "stop_link"),
            {
                "en": "Your phone is ready at {shop}. Photos and details: {link} Stop: {stop_link}",
                "fr": "Votre téléphone est prêt chez {shop}. Photos et détails : {link} "
                "Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "ticket.cancelled",
            "rekebo_ticket_cancelled",
            ("shop", "link", "stop_link"),
            {
                "en": "{shop} cancelled the repair. See why: {link} Stop: {stop_link}",
                "fr": "{shop} a annulé la réparation. Voir pourquoi : {link} Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "ticket.confirm_collection",
            "rekebo_ticket_confirm",
            ("shop", "link", "stop_link"),
            {
                "en": "{shop} says you got your phone back. Please confirm: {link} "
                "Stop: {stop_link}",
                "fr": "{shop} indique que vous avez récupéré votre téléphone. Confirmez : {link} "
                "Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "ticket.review_invite",
            "rekebo_review_invite",
            ("shop", "link", "stop_link"),
            {
                "en": "How was your repair at {shop}? Your review helps others: {link} "
                "Stop: {stop_link}",
                "fr": "Comment était votre réparation chez {shop} ? Votre avis aide les autres : "
                "{link} Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "message.new_for_shop",
            "rekebo_message_shop",
            ("item", "code", "link", "stop_link"),
            {
                "en": "New message about {item} (#{code}). Reply to this message or open: {link} "
                "Stop: {stop_link}",
                "fr": "Nouveau message pour {item} (#{code}). Répondez à ce message ou ouvrez : "
                "{link} Stop : {stop_link}",
            },
            topic="messages",
        ),
        MessageTemplate(
            "message.new_for_customer",
            "rekebo_message_customer",
            ("shop", "code", "link", "stop_link"),
            {
                "en": "{shop} sent you a message (#{code}). Reply to this message or open: {link} "
                "Stop: {stop_link}",
                "fr": "{shop} vous a écrit (#{code}). Répondez à ce message ou ouvrez : {link} "
                "Stop : {stop_link}",
            },
            topic="messages",
        ),
        MessageTemplate(
            "dispute.opened_for_shop",
            "rekebo_dispute_shop",
            ("code", "link"),
            {
                "en": "A customer opened a case about a repair (#{code}). Please answer within 3 "
                "days: {link}",
                "fr": "Un client a ouvert un dossier sur une réparation (#{code}). Merci de "
                "répondre sous 3 jours : {link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "dispute.update_for_shop",
            "rekebo_dispute_shop_update",
            ("code", "link"),
            {
                "en": "There is news on your case (#{code}). Open it: {link}",
                "fr": "Il y a du nouveau sur votre dossier (#{code}). Ouvrez-le : {link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "dispute.opened_for_customer",
            "rekebo_dispute_customer",
            ("shop", "code", "link", "stop_link"),
            {
                "en": "{shop} opened a case about your repair (#{code}). You can answer here: "
                "{link} Stop: {stop_link}",
                "fr": "{shop} a ouvert un dossier sur votre réparation (#{code}). Vous pouvez "
                "répondre ici : {link} Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "dispute.update_for_customer",
            "rekebo_dispute_customer_update",
            ("shop", "code", "link", "stop_link"),
            {
                "en": "There is news on your case with {shop} (#{code}). Open it: {link} "
                "Stop: {stop_link}",
                "fr": "Il y a du nouveau sur votre dossier avec {shop} (#{code}). Ouvrez-le : "
                "{link} Stop : {stop_link}",
            },
            topic="repair_updates",
        ),
        MessageTemplate(
            "reminder.warranty_expiry",
            "rekebo_reminder_warranty",
            ("date", "link", "stop_link"),
            {
                "en": "The warranty on a repair ends on {date}. Check your device now: {link} "
                "Stop: {stop_link}",
                "fr": "La garantie d'une réparation se termine le {date}. "
                "Vérifiez votre appareil : {link} Stop : {stop_link}",
            },
            topic="reminders",
        ),
        MessageTemplate(
            "reminder.battery_check",
            "rekebo_reminder_battery",
            ("link", "stop_link"),
            {
                "en": "Time for a quick battery check on your device: {link} Stop: {stop_link}",
                "fr": "C'est le moment de vérifier la batterie de votre appareil : {link} "
                "Stop : {stop_link}",
            },
            topic="reminders",
        ),
        MessageTemplate(
            "shop.weekly_summary",
            "rekebo_weekly_summary",
            ("customers", "amount", "link"),
            {
                "en": "Your week on Rekebo: {customers} customers approved repairs worth {amount}. "
                "Details: {link}",
                "fr": "Votre semaine sur Rekebo : {customers} clients ont approuvé des réparations "
                "pour {amount}. Détails : {link}",
            },
            topic="shop_summary",
        ),
    )
}

TOPICS = tuple(sorted({t.topic for t in TEMPLATES.values() if t.topic}))


def body_language(key: str, lang: str) -> str:
    return lang if lang in TEMPLATES[key].bodies else "en"


def ordered_params(key: str, variables: Mapping[str, str]) -> list[str]:
    return [variables[p] for p in TEMPLATES[key].params]


def render(key: str, lang: str, variables: Mapping[str, str]) -> str:
    template = TEMPLATES[key]
    return template.bodies[body_language(key, lang)].format(
        **{p: variables[p] for p in template.params}
    )
