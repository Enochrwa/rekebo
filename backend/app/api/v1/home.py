"""The signed-in customer's home summary (S34): one small call instead of two long lists, so the
first screen stays light on data. A composition router: the module facades own the rules."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import CurrentPrincipal
from app.api.v1.quotes import _who
from app.core.clock import utcnow
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.quotes import service as quotes
from app.modules.requests import service as requests
from app.modules.tickets import service as tickets
from app.modules.tickets.schemas import HomeOut, HomeRepairOut, HomeRequestOut, ShopRef
from app.modules.tickets.service import pure

router = APIRouter(tags=["home"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
# How many waiting requests are looked at to find one that already has quotes.
REQUEST_WINDOW = 10


def _quotes_ctx(request: Request) -> quotes.QuotesContext:
    ctx: quotes.QuotesContext = request.app.state.quotes
    return ctx


QuotesCtx = Annotated[quotes.QuotesContext, Depends(_quotes_ctx)]


@router.get("/me/home", response_model=HomeOut, summary="What needs my attention")
async def my_home(
    session: DbSession, ctx: QuotesCtx, principal: CurrentPrincipal, lang: LangQ = "rw"
) -> HomeOut:
    # The same merge as "my repairs": anything asked as a guest with this phone follows.
    ref = await _who(session, ctx, principal, None)
    now = utcnow()
    active, active_total = await tickets.active_mine(session, ref, limit=10)
    waiting, waiting_total = await requests.waiting_requests(
        session, customer_ref=ref, now=now, limit=REQUEST_WINDOW
    )
    counts = await quotes.counts_for_requests(session, [r.id for r in waiting]) if waiting else {}
    # A repair that is ready to collect comes first; otherwise the newest one.
    ticket = next((t for t in active if t.status == "ready"), active[0] if active else None)
    # A request with quotes to compare comes first; otherwise the newest one.
    request = next(
        (r for r in waiting if counts.get(r.id, (0, None))[0] > 0),
        waiting[0] if waiting else None,
    )

    ids = [x.category_id for x in (ticket, request) if x is not None]
    names = {
        c.id: catalog.category_name(c, lang) for c in await catalog.get_categories(session, ids)
    }
    repair_out = None
    if ticket is not None:
        shop = await businesses.get_business(session, ticket.business_id)
        repair_out = HomeRepairOut(
            ticket_id=ticket.id,
            request_id=ticket.request_id,
            item=names.get(ticket.category_id, ""),
            shop=ShopRef(id=shop.id, name=shop.name, slug=shop.slug),
            status=ticket.status,
            step=tickets.REPAIR_PATH.index(ticket.status) + 1,
            steps=len(tickets.REPAIR_PATH),
            promised_ready_at=ticket.promised_ready_at,
            overdue=pure.is_overdue(ticket.status, ticket.promised_ready_at, now),
        )
    request_out = None
    if request is not None:
        request_out = HomeRequestOut(
            request_id=request.id,
            item=names.get(request.category_id, ""),
            quote_count=counts.get(request.id, (0, None))[0],
            created_at=request.created_at,
        )
    return HomeOut(
        repair=repair_out,
        repairs_active=active_total,
        request=request_out,
        requests_waiting=waiting_total,
    )
