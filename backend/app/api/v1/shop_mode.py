"""Shop mode on the phone (S10-02): every shop I work in, with what needs doing, in ONE request.

On a weak connection the app must not make one call per shop. The counts are the same ones the
web dashboard shows (`build_dashboard`); this file only walks the person's shops and tells the
database which shop each count is for, one at a time (row-level security stays on).
"""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import BusinessCtx, CurrentPrincipal
from app.api.v1.tickets import build_dashboard
from app.core.clock import utcnow
from app.db.rls import set_rls_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.tickets.schemas import DashboardOut

router = APIRouter(tags=["mobile"])

MAX_SHOPS = 10


class ShopModeShop(BaseModel):
    id: UUID
    slug: str
    name: str
    role: str
    verification_tier: str
    status: str
    counts: DashboardOut | None = Field(
        default=None, description="Null for a shop that is not active: nothing to work on yet."
    )
    needs_attention: int = Field(
        description="New requests + overdue repairs + ready for collection + unread messages."
    )


class ShopModeTotals(BaseModel):
    shops: int
    new_requests: int
    active_repairs: int
    ready_for_collection: int
    unread_messages: int
    needs_attention: int


class ShopModeOut(BaseModel):
    shops: list[ShopModeShop]
    totals: ShopModeTotals
    generated_at: datetime


def attention_of(c: DashboardOut) -> int:
    return c.new_requests + c.overdue + c.ready_for_collection + c.unread_messages


@router.get(
    "/me/shop-mode",
    response_model=ShopModeOut,
    summary="My shops with what needs doing (one call for the phone)",
    description=f"At most {MAX_SHOPS} shops. Every role sees its own shops; counts are per shop.",
)
async def shop_mode(
    principal: CurrentPrincipal, session: DbSession, ctx: BusinessCtx
) -> ShopModeOut:
    mine = await businesses.my_businesses(session, ctx, user_id=principal.user_id)
    shops: list[ShopModeShop] = []
    for b in mine[:MAX_SHOPS]:
        counts: DashboardOut | None = None
        if b["status"] == "active":
            await set_rls_context(session, user_id=principal.user_id, business_id=b["id"])
            counts = await build_dashboard(session, b["id"], principal.user_id)
        shops.append(
            ShopModeShop(
                id=b["id"],
                slug=b["slug"],
                name=b["name"],
                role=b["role"],
                verification_tier=b["verification_tier"],
                status=b["status"],
                counts=counts,
                needs_attention=attention_of(counts) if counts else 0,
            )
        )
    await set_rls_context(session, user_id=principal.user_id)
    live = [s.counts for s in shops if s.counts]
    return ShopModeOut(
        shops=shops,
        totals=ShopModeTotals(
            shops=len(shops),
            new_requests=sum(c.new_requests for c in live),
            active_repairs=sum(c.active_repairs for c in live),
            ready_for_collection=sum(c.ready_for_collection for c in live),
            unread_messages=sum(c.unread_messages for c in live),
            needs_attention=sum(s.needs_attention for s in shops),
        ),
        generated_at=utcnow(),
    )
