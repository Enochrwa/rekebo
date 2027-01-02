"""The in-app route a push opens. Built only from ids the server already knows; the app checks
it against its own allowlist again (a notification is input)."""

import re
from collections.abc import Mapping

_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
NOTICES = "/notices"


def _id(ids: Mapping[str, object], key: str) -> str | None:
    value = ids.get(key)
    return value if isinstance(value, str) and _ID.match(value) else None


def path_for(kind: str, ids: Mapping[str, object]) -> str:
    business, request = _id(ids, "business_id"), _id(ids, "request_id")
    conversation, dispute = _id(ids, "conversation_id"), _id(ids, "dispute_id")
    shop_side = kind.endswith("_for_shop") or kind == "request.new"
    if kind.startswith("billing."):
        return f"/biz/{business}/billing" if business else NOTICES
    if kind.startswith("hold.shop_"):
        ticket = _id(ids, "ticket_id")
        return f"/biz/{business}/repair?ticketId={ticket}" if business and ticket else NOTICES
    if kind.startswith("hold."):
        return f"/requests/{request}" if request else "/requests"
    if kind.startswith(("partreq.", "partorder.")):
        side = "part-asks" if kind.startswith("partreq.") else "part-orders"
        return f"/biz/{business}/{side}" if business else NOTICES
    if kind.startswith(("supplier.", "parts.")):
        return f"/biz/{business}/supplier" if business else NOTICES
    if kind.startswith("tradein."):
        trade_in = _id(ids, "trade_in_id")
        if kind.startswith("tradein.shop_"):
            return f"/biz/{business}/trade-ins" if business else NOTICES
        return f"/trade-ins/{trade_in}" if trade_in else "/trade-ins"
    if kind.startswith("fleet."):
        organisation = _id(ids, "organization_id")
        if kind.startswith("fleet.shop_"):
            if business and request:
                return f"/biz/{business}/fleet/{request}"
            return NOTICES
        if kind == "fleet.invited":
            return "/fleet"
        return f"/fleet/{organisation}/requests/{request}" if organisation and request else "/fleet"
    if kind.startswith("agent."):
        return "/agent/earnings"
    if kind.startswith("cheki."):
        inspection = _id(ids, "inspection_id")
        if kind.startswith("cheki.inspector_"):
            return "/cheki/inspector"
        return f"/cheki/{inspection}" if inspection else "/cheki"
    if kind.startswith("listing."):
        return f"/biz/{business}/sell" if business else NOTICES
    if kind.startswith("arrival."):
        arrival = _id(ids, "arrival_id")
        return f"/arrivals/{arrival}" if arrival else "/arrivals"
    if kind.startswith("community."):
        if kind in ("community.question_for_shop", "community.story_published_for_shop"):
            return f"/biz/{business}/community" if business else NOTICES
        if kind in ("community.story_request", "community.answer"):
            return "/community"
        return NOTICES
    if kind == "privacy.export_ready":
        return "/privacy"
    if kind.startswith("message."):
        if business and conversation:
            return f"/biz/{business}/messages/{conversation}"
        return f"/messages/{conversation}" if conversation else "/messages"
    if kind.startswith("dispute."):
        if shop_side and business and dispute:
            return f"/biz/{business}/dispute?did={dispute}"
        return f"/dispute?id={dispute}" if dispute and not shop_side else NOTICES
    if kind.startswith("ticket."):
        return f"/biz/{business}/repairs" if shop_side and business else "/repairs"
    if kind.startswith(("request.", "quote.")):
        if shop_side and business and request:
            return f"/biz/{business}/requests/{request}"
        return f"/requests/{request}" if request else "/requests"
    return NOTICES
