"""What a push says. Always generic: no names, phone numbers, amounts or message text, because a
lock screen is a public place. The only specifics are the kind and the in-app route to open."""

from collections.abc import Mapping

DEFAULT_LANG = "rw"
Words = Mapping[str, tuple[str, str]]  # lang -> (title, body)

# Topic names match the notification preference topics (core.message_templates).
_GENERIC: Words = {
    "rw": ("Rekebo", "Hari amakuru mashya. Fungura Rekebo urebe."),
    "en": ("Rekebo", "You have news. Open Rekebo to see it."),
    "fr": ("Rekebo", "Vous avez du nouveau. Ouvrez Rekebo pour le voir."),
}

_BY_PREFIX: Mapping[str, Words] = {
    "request.new": {
        "rw": ("Isabwa nshya", "Hari isabwa nshya y'igikoresho mu gace kawe."),
        "en": ("New request", "A new repair request is waiting near you."),
        "fr": ("Nouvelle demande", "Une nouvelle demande de réparation est près de chez vous."),
    },
    "request.": {
        "rw": ("Isabwa yawe", "Hari ibishya ku isabwa yawe."),
        "en": ("Your request", "There is an update on your request."),
        "fr": ("Votre demande", "Il y a du nouveau sur votre demande."),
    },
    "quote.": {
        "rw": ("Igiciro", "Hari ibishya ku giciro."),
        "en": ("Quote", "There is an update on a quote."),
        "fr": ("Devis", "Il y a du nouveau sur un devis."),
    },
    "ticket.": {
        "rw": ("Gusana", "Hari ibishya ku gikoresho cyawe kiri gusanwa."),
        "en": ("Repair", "There is an update on your repair."),
        "fr": ("Réparation", "Il y a du nouveau sur votre réparation."),
    },
    "message.": {
        "rw": ("Ubutumwa bushya", "Hari ubutumwa bushya kuri Rekebo."),
        "en": ("New message", "You have a new message on Rekebo."),
        "fr": ("Nouveau message", "Vous avez un nouveau message sur Rekebo."),
    },
    "dispute.": {
        "rw": ("Ikibazo", "Hari ibishya ku kibazo cyatanzwe."),
        "en": ("Case", "There is an update on a case."),
        "fr": ("Litige", "Il y a du nouveau sur un litige."),
    },
    "reminder.": {
        "rw": ("Kwibutsa", "Igihe cyo kwita ku gikoresho cyawe."),
        "en": ("Reminder", "Time to look after one of your devices."),
        "fr": ("Rappel", "Il est temps de prendre soin d'un de vos appareils."),
    },
    "hold.": {
        "rw": ("Amafaranga", "[rw-todo] Hari ibishya ku mafaranga y'igarantiri."),
        "en": ("Deposit", "There is an update on a repair deposit."),
        "fr": ("Acompte", "Il y a du nouveau sur un acompte de réparation."),
    },
    "billing.": {
        "rw": ("Kwishyura", "[rw-todo] Hari ibishya ku kwishyura kwa konti y'iduka."),
        "en": ("Billing", "There is an update on your shop's plan."),
        "fr": ("Facturation", "Il y a du nouveau sur l'offre de votre boutique."),
    },
    "supplier.": {
        "rw": ("Umucuruzi w'ibyuma", "[rw-todo] Hari ibishya ku busabe bwawe bwo gucuruza ibyuma."),
        "en": ("Parts supplier", "There is an update on your supplier account."),
        "fr": ("Fournisseur de pièces", "Il y a du nouveau sur votre compte fournisseur."),
    },
    "parts.": {
        "rw": ("Ibyuma bisimbura", "[rw-todo] Reba urutonde rw'ibyuma byawe."),
        "en": ("Your parts list", "Your parts list needs a look."),
        "fr": ("Votre liste de pièces", "Votre liste de pièces demande un coup d'œil."),
    },
    "tradein.shop_": {
        "rw": ("Kugurana", "[rw-todo] Hari ibishya ku gikoresho umukiriya ashaka kugurana."),
        "en": ("Trade-ins", "There is news on a trade-in."),
        "fr": ("Reprises", "Il y a du nouveau sur une reprise."),
    },
    "tradein.": {
        "rw": ("Kugurana", "[rw-todo] Hari ibishya ku gikoresho ushaka kugurana."),
        "en": ("Your trade-in", "There is news on your trade-in."),
        "fr": ("Votre reprise", "Il y a du nouveau sur votre reprise."),
    },
    "fleet.shop_": {
        "rw": ("Ibigo", "[rw-todo] Hari ibishya ku busabe bw'ikigo bwo gusana."),
        "en": ("Group quotes", "There is news on an organisation's repair request."),
        "fr": ("Devis groupés", "Il y a du nouveau sur une demande d'une organisation."),
    },
    "fleet.invited": {
        "rw": ("Ikigo", "[rw-todo] Watumiwe mu kigo."),
        "en": ("Organisation", "You have been invited to an organisation."),
        "fr": ("Organisation", "Vous avez été invité dans une organisation."),
    },
    "fleet.": {
        "rw": ("Ikigo", "[rw-todo] Hari ibishya ku busabe bw'ikigo cyawe."),
        "en": ("Your organisation", "There is news on a group request."),
        "fr": ("Votre organisation", "Il y a du nouveau sur une demande groupée."),
    },
    "cheki.inspector_": {
        "rw": ("Cheki", "[rw-todo] Hari ibishya ku murimo wawe w'ubugenzuzi."),
        "en": ("Cheki inspector", "There is news on your inspector work."),
        "fr": ("Inspecteur Cheki", "Du nouveau dans votre activité d'inspection."),
    },
    "cheki.": {
        "rw": ("Cheki", "[rw-todo] Hari ibishya ku igenzura wasabye."),
        "en": ("Your inspection", "There is news on your inspection."),
        "fr": ("Votre inspection", "Il y a du nouveau sur votre inspection."),
    },
    "agent.": {
        "rw": ("Umukozi wo mu murima", "[rw-todo] Wishyuwe amafaranga yo kwandikisha amaduka."),
        "en": ("Field agent", "A payout for your shops has been sent."),
        "fr": ("Agent de terrain", "Un paiement pour vos boutiques a été envoyé."),
    },
    "listing.": {
        "rw": ("Ibikoresho bigurishwa", "[rw-todo] Reba ibikoresho washyize ku isoko."),
        "en": ("Your listings", "A device you listed needs a look."),
        "fr": ("Vos annonces", "Un appareil mis en vente demande un coup d'œil."),
    },
    "partreq.": {
        "rw": ("Ibyuma bisimbura", "[rw-todo] Iduka rirasaba igikoresho ufite."),
        "en": ("Part request", "There is news on a part request sent to you."),
        "fr": ("Demande de pièce", "Du nouveau sur une demande de pièce reçue."),
    },
    "partorder.": {
        "rw": ("Ibyuma bisimbura", "[rw-todo] Hari ibishya ku cyuma wasabye."),
        "en": ("Your part request", "A supplier answered or your request changed."),
        "fr": ("Votre demande de pièce", "Un fournisseur a répondu ou la demande a changé."),
    },
    "arrival.restock": {
        "rw": ("Byongeye kuboneka", "[rw-todo] Icyo wabitse cyongeye kuboneka."),
        "en": ("Back in stock", "Something you saved is back in stock."),
        "fr": ("De retour en stock", "Un article enregistré est de nouveau en stock."),
    },
    "arrival.price_drop": {
        "rw": ("Igiciro cyagabanutse", "[rw-todo] Igiciro cy'icyo wabitse cyagabanutse."),
        "en": ("Price drop", "Something you saved now costs less."),
        "fr": ("Baisse de prix", "Un article enregistré coûte moins cher."),
    },
    "arrival.drop": {
        "rw": ("Byageze", "[rw-todo] Icyo wasabye kumenyeshwa ubu kiragurishwa."),
        "en": ("On sale now", "Something you were waiting for is on sale."),
        "fr": ("En vente", "Un article que vous attendiez est en vente."),
    },
    "community.story_request": {
        "rw": ("Wemera?", "[rw-todo] Iduka rirasaba uruhushya."),
        "en": (
            "Your permission is needed",
            "A shop asks to share your repair. Nothing is public unless you agree.",
        ),
        "fr": (
            "Votre accord",
            "Une boutique souhaite partager votre réparation. Rien n'est public sans votre accord.",
        ),
    },
    "community.question": {
        "rw": ("Ikibazo gishya", "[rw-todo] Umukiriya yabajije."),
        "en": ("New question", "Someone asked your shop a question."),
        "fr": ("Nouvelle question", "Quelqu'un a posé une question à votre boutique."),
    },
    "community.answer": {
        "rw": ("Igisubizo", "[rw-todo] Iduka ryasubije."),
        "en": ("You have an answer", "A shop answered your question."),
        "fr": ("Vous avez une réponse", "Une boutique a répondu à votre question."),
    },
    "community.": {
        "rw": ("Rekebo", "[rw-todo] Hari amakuru mashya."),
        "en": ("Community update", "There is news about your story or report."),
        "fr": ("Communauté", "Du nouveau sur votre histoire ou votre signalement."),
    },
    "arrival.": {
        "rw": ("Ibishya byageze", "[rw-todo] Hari ibishya bihuye n'ibyo ukurikira."),
        "en": ("New arrival", "Something new matches what you follow."),
        "fr": ("Nouveauté", "Une nouveauté correspond à ce que vous suivez."),
    },
    "privacy.export_ready": {
        "rw": ("Amakuru yawe", "Dosiye y'amakuru yawe irateguwe."),
        "en": ("Your data", "Your data export is ready."),
        "fr": ("Vos données", "Votre export de données est prêt."),
    },
}

# Preference topic a kind belongs to; None means it cannot be switched off.
_TOPIC: tuple[tuple[str, str | None], ...] = (
    ("request.new", "new_requests"),
    ("request.", "request_updates"),
    ("quote.", "quote_updates"),
    ("ticket.", "repair_updates"),
    ("message.", "messages"),
    ("dispute.", None),
    ("privacy.", None),
    ("billing.", None),
    ("hold.", None),
    ("supplier.", None),
    ("parts.", None),
    ("partreq.", None),
    ("listing.", None),
    ("tradein.", None),
    ("fleet.", None),
    ("cheki.", None),
    ("agent.", None),
    ("partorder.", None),
    ("arrival.", None),  # switched in the arrivals preferences
    ("community.", None),
)


def _match(kind: str) -> Words:
    for prefix, words in _BY_PREFIX.items():
        if kind.startswith(prefix):
            return words
    return _GENERIC


def words(kind: str, lang: str) -> tuple[str, str]:
    table = _match(kind)
    return table.get(lang) or table[DEFAULT_LANG]


def topic_of(kind: str) -> str | None:
    for prefix, topic in _TOPIC:
        if kind.startswith(prefix):
            return topic
    return None


def channel_of(kind: str) -> str:
    return "messages" if kind.startswith("message.") else "default"
