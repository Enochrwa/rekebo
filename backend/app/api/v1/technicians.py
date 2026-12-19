"""Technician Passport API (S8-02): the person's own profile, the public page, shop endorsements
and the staff queue that verifies credentials. A composition router over technicians, shops and
the catalogue."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    BusinessPrincipal,
    CurrentPrincipal,
    StaffPrincipal,
    require_membership,
    require_permission,
)
from app.core.clock import utcnow
from app.core.config import get_settings
from app.core.errors import NotFound
from app.db.rls import system_context
from app.db.session import DbSession
from app.modules.businesses import service as businesses
from app.modules.catalog import service as catalog
from app.modules.technicians import service
from app.modules.technicians.models import TechnicianCredential, TechnicianProfile
from app.modules.technicians.schemas import (
    CategoryCount,
    CredentialIn,
    CredentialOut,
    EndorseIn,
    EndorsementOut,
    JobsOut,
    MyPassportOut,
    ProfileIn,
    ProfileOut,
    PublicTechnicianOut,
    QueueItemOut,
    QueueOut,
    RatingOut,
    ReviewCredentialIn,
    ShopMini,
    TeamEndorsementOut,
)

router = APIRouter(tags=["technicians"])
LangQ = Annotated[str, Query(pattern="^(rw|en|fr)$")]
Managers = Annotated[BusinessPrincipal, Depends(require_membership("owner", "manager"))]
Moderators = Annotated[StaffPrincipal, Depends(require_permission("business.moderate"))]
ALL_ROLES = ("owner", "manager", "technician", "cashier")


def _url(code: str) -> str:
    return f"{get_settings().web_public_url.rstrip('/')}/t/{code}"


def _credential(c: TechnicianCredential) -> CredentialOut:
    return CredentialOut(
        id=c.id,
        kind=c.kind,
        title=c.title,
        issuer=c.issuer,
        year=c.year,
        status=c.status,
        truth_label="inspected" if c.status == "verified" else "reported",
        review_note=c.review_note,
    )


async def _profile_out(session: AsyncSession, profile: TechnicianProfile) -> ProfileOut:
    creds = await service.credentials_of(session, profile.id)
    return ProfileOut(
        id=profile.id,
        public_code=profile.public_code,
        public_url=_url(profile.public_code),
        display_name=profile.display_name,
        headline=profile.headline,
        bio=profile.bio,
        skill_category_ids=list(profile.skill_category_ids),
        languages=list(profile.languages),
        started_year=profile.started_year,
        visibility=profile.visibility,
        show_shops=profile.show_shops,
        credentials=[_credential(c) for c in creds],
    )


async def _public(
    session: AsyncSession, facts: service.PassportFacts, lang: str
) -> PublicTechnicianOut:
    profile, jobs = facts.profile, facts.jobs
    async with system_context(session):
        wanted = list({cid for cid, _ in jobs["by_category"]} | set(profile.skill_category_ids))
        names = {
            c.id: catalog.category_name(c, lang)
            for c in await catalog.get_categories(session, wanted)
        }
        shops: dict[UUID, ShopMini] = {}
        if profile.show_shops:
            ids = set(jobs["business_ids"]) | {e.business_id for e in facts.endorsements}
            for business_id in ids:
                b = await businesses.get_business(session, business_id)
                shops[business_id] = ShopMini(name=b.name, slug=b.slug)
    first: datetime | None = jobs["first_at"]
    timed: int = jobs["timed"]
    rating = (
        RatingOut(average=round(jobs["rating_average"], 1), count=jobs["rating_count"])
        if jobs["rating_count"] >= service.MIN_RATINGS_SHOWN and jobs["rating_average"] is not None
        else None
    )
    return PublicTechnicianOut(
        public_code=profile.public_code,
        display_name=profile.display_name,
        headline=profile.headline,
        bio=profile.bio,
        languages=list(profile.languages),
        started_year=profile.started_year,
        skills=[names[c] for c in profile.skill_category_ids if c in names],
        jobs=JobsOut(
            total=jobs["total"],
            confirmed=jobs["confirmed"],
            since_month=first.strftime("%Y-%m") if first else None,
            shops=len(jobs["business_ids"]),
            on_time_percent=(
                round(100 * jobs["on_time"] / timed) if timed >= service.MIN_TIMED_JOBS else None
            ),
            by_category=[
                CategoryCount(category=names.get(cid, ""), count=n)
                for cid, n in jobs["by_category"]
            ],
            truth_label="measured",
        ),
        rating=rating,
        credentials=[_credential(c) for c in facts.credentials if c.status != "rejected"],
        endorsements=(
            [
                EndorsementOut(shop=shops[e.business_id], since=e.created_at)
                for e in facts.endorsements
                if e.business_id in shops
            ]
            if profile.show_shops
            else []
        ),
        shops=list(shops.values()),
    )


# --- the technician -----------------------------------------------------------------------------


@router.get("/me/technician-profile", response_model=MyPassportOut)
async def my_passport(
    session: DbSession, principal: CurrentPrincipal, lang: LangQ = "rw"
) -> MyPassportOut:
    profile = await service.mine(session, principal.user_id)
    if profile is None:
        return MyPassportOut(profile=None, preview=None)
    facts = await service.passport_facts(session, profile)
    return MyPassportOut(
        profile=await _profile_out(session, profile), preview=await _public(session, facts, lang)
    )


@router.put("/me/technician-profile", response_model=ProfileOut)
async def save_my_profile(
    body: ProfileIn, session: DbSession, principal: CurrentPrincipal
) -> ProfileOut:
    if body.skill_category_ids:
        await catalog.require_active(session, list(body.skill_category_ids))
    profile = await service.save_profile(
        session, user_id=principal.user_id, data=body.model_dump(), now=utcnow()
    )
    return await _profile_out(session, profile)


@router.post("/me/technician-profile/credentials", response_model=CredentialOut, status_code=201)
async def add_credential(
    body: CredentialIn, session: DbSession, principal: CurrentPrincipal
) -> CredentialOut:
    profile = await service.mine(session, principal.user_id)
    if profile is None:
        raise NotFound("technician.no_profile")
    return _credential(
        await service.add_credential(session, profile=profile, data=body.model_dump())
    )


@router.delete("/me/technician-profile/credentials/{credential_id}", status_code=204)
async def remove_credential(
    credential_id: UUID, session: DbSession, principal: CurrentPrincipal
) -> Response:
    profile = await service.mine(session, principal.user_id)
    if profile is None:
        raise NotFound("technician.no_profile")
    await service.remove_credential(session, profile=profile, credential_id=credential_id)
    return Response(status_code=204)


# --- public -------------------------------------------------------------------------------------


@router.get("/public/t/{code}", response_model=PublicTechnicianOut)
async def public_passport(
    code: str, session: DbSession, response: Response, lang: LangQ = "rw"
) -> PublicTechnicianOut:
    facts = await service.public_facts(session, code)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex"
    return await _public(session, facts, lang)


# --- the shop -----------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/technicians", response_model=list[TeamEndorsementOut])
async def team(
    business_id: UUID, principal: Managers, session: DbSession
) -> list[TeamEndorsementOut]:
    rows = await service.team_endorsements(session, principal.business_id)
    return [
        TeamEndorsementOut(
            id=e.id,
            technician_code=p.public_code,
            technician_name=p.display_name,
            created_at=e.created_at,
        )
        for e, p in rows
    ]


@router.post(
    "/businesses/{business_id}/technicians", response_model=TeamEndorsementOut, status_code=201
)
async def endorse(
    business_id: UUID, body: EndorseIn, principal: Managers, session: DbSession
) -> TeamEndorsementOut:
    members = await businesses.member_ids(session, principal.business_id, roles=ALL_ROLES)
    row, profile = await service.endorse(
        session,
        business_id=principal.business_id,
        code=body.code,
        member_user_ids=members,
        by_user_id=principal.user_id,
    )
    return TeamEndorsementOut(
        id=row.id,
        technician_code=profile.public_code,
        technician_name=profile.display_name,
        created_at=row.created_at,
    )


@router.delete("/businesses/{business_id}/technicians/{endorsement_id}", status_code=204)
async def withdraw(
    business_id: UUID, endorsement_id: UUID, principal: Managers, session: DbSession
) -> Response:
    await service.withdraw_endorsement(
        session, business_id=principal.business_id, endorsement_id=endorsement_id, now=utcnow()
    )
    return Response(status_code=204)


# --- staff --------------------------------------------------------------------------------------


@router.get("/admin/technicians/credentials", response_model=QueueOut)
async def credential_queue(
    _: Moderators,
    session: DbSession,
    status: Annotated[str, Query(pattern="^(reported|verified|rejected)$")] = "reported",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> QueueOut:
    rows = await service.queue(session, status=status, limit=limit)
    return QueueOut(
        items=[
            QueueItemOut(
                credential=_credential(c),
                technician_code=p.public_code,
                technician_name=p.display_name,
                created_at=c.created_at,
            )
            for c, p in rows
        ]
    )


@router.post("/admin/technicians/credentials/{credential_id}/review", response_model=CredentialOut)
async def review_credential(
    credential_id: UUID, body: ReviewCredentialIn, staff: Moderators, session: DbSession
) -> CredentialOut:
    row: Any = await service.review_credential(
        session,
        credential_id=credential_id,
        reviewer_id=staff.user_id,
        verdict=body.verdict,
        note=body.note,
        now=utcnow(),
    )
    return _credential(row)
