"""Create and update businesses (S2-05)."""

import secrets
from datetime import datetime, time, timedelta
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, Forbidden, NotFound
from app.core.phone import normalise_phone
from app.db.rls import set_rls_context
from app.db.uuid7 import uuid7
from app.modules.audit import service as audit
from app.modules.billing import service as billing
from app.modules.businesses import repo
from app.modules.businesses.models import Business, BusinessHour, Membership
from app.modules.businesses.reserved_slugs import normalise_slug, slug_problem, terms_problem
from app.modules.businesses.schemas import BusinessCreateIn, BusinessUpdateIn, HourIn
from app.modules.businesses.service import indexing, verification
from app.modules.businesses.service.context import BusinessContext
from app.modules.catalog import service as catalog
from app.modules.geo import service as geo
from app.modules.media import service as media

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
# Generous country bounding boxes (lat_min, lat_max, lng_min, lng_max): catches swapped or
# mistyped coordinates without needing polygons.
COUNTRY_BBOX = {"RW": (-3.0, -0.9, 28.8, 31.0)}
MAX_HOURS_PER_DAY = 4


def _problems(*pairs: tuple[str, str]) -> AppError:
    return AppError(
        "validation.failed",
        status=422,
        title="Validation failed",
        extra={"errors": [{"field": f, "code": c} for f, c in pairs]},
    )


def new_public_code() -> str:
    return "".join(secrets.choice(CROCKFORD) for _ in range(12))  # 60 bits


async def _slug_problem(session: AsyncSession, slug: str) -> str | None:
    """Structure, hard-reserved names, then the admin-editable terms (normalised matching)."""
    return slug_problem(slug) or terms_problem(slug, await repo.reserved_terms(session))


async def slug_status(session: AsyncSession, raw: str) -> tuple[str, str | None]:
    slug = normalise_slug(raw)
    problem = await _slug_problem(session, slug)
    if problem:
        return slug, problem
    return slug, "slug.taken" if await repo.slug_taken(session, slug) else None


def _phone(value: str | None, field: str, country: str) -> str | None:
    if value is None or not value.strip():
        return None
    e164 = normalise_phone(value, country)
    if e164 is None:
        raise _problems((field, "phone.invalid"))
    return e164


def _check_location(lat: float, lng: float, country: str) -> None:
    box = COUNTRY_BBOX.get(country)
    if box and not (box[0] <= lat <= box[1] and box[2] <= lng <= box[3]):
        raise _problems(("location", "location.out_of_country"))


def _hours(business_id: UUID, hours: list[HourIn]) -> list[BusinessHour]:
    per_day: dict[int, list[HourIn]] = {}
    for h in hours:
        per_day.setdefault(h.weekday, []).append(h)
    rows: list[BusinessHour] = []
    for day, items in per_day.items():
        items.sort(key=lambda h: h.opens)
        if len(items) > MAX_HOURS_PER_DAY:
            raise _problems(("hours", "hours.too_many_intervals"))
        prev_close: time | None = None
        for h in items:
            if prev_close is not None and h.opens < prev_close:
                raise _problems(("hours", "hours.overlap"))
            prev_close = h.closes
            rows.append(
                BusinessHour(business_id=business_id, weekday=day, opens=h.opens, closes=h.closes)
            )
    return rows


async def _validate_area(session: AsyncSession, area_id: UUID) -> None:
    area = await geo.get_area(session, area_id)
    if area is None or area.level == "province":
        raise _problems(("admin_area_id", "admin_area.invalid"))


async def _resolve_area(
    session: AsyncSession, area_id: UUID, lat: float | None, lng: float | None
) -> UUID:
    """Validate the chosen area and, when sector polygons are loaded, refine it from the GPS pin.

    * pin inside a known sector of the chosen district → the shop is stored at SECTOR precision;
    * pin inside a sector of a *different* district (or a different sector than the one picked)
      → 422 `location.area_mismatch`: almost always a wrong district/pin, never silently stored;
    * no polygons loaded / pin outside every polygon → keep what the owner chose."""
    await _validate_area(session, area_id)
    area = await geo.get_area(session, area_id)
    assert area is not None
    if lat is None or lng is None or area.level not in ("district", "sector"):
        return area.id
    sector = await geo.locate_sector(session, lat=lat, lng=lng)
    if sector is None:
        return area.id
    district_id = area.id if area.level == "district" else area.parent_id
    if sector.parent_id != district_id or (area.level == "sector" and sector.id != area.id):
        raise _problems(("location", "location.area_mismatch"))
    return sector.id


async def create_business(
    session: AsyncSession,
    ctx: BusinessContext,
    *,
    user_id: UUID,
    data: BusinessCreateIn,
    now: datetime,
    ip_hash: str | None,
    as_agent: bool = False,
) -> Business:
    """`as_agent=True`: a field agent creates the shop for an owner who has not signed up yet —
    no owner membership is created (the claim flow adds it) and the per-user shop cap is skipped."""
    slug = normalise_slug(data.slug)
    if problem := await _slug_problem(session, slug):
        raise _problems(("slug", problem))
    if (
        not as_agent
        and await repo.count_owned_by(session, user_id) >= ctx.settings.max_businesses_per_user
    ):
        raise AppError("business.limit_reached", status=403, title="Too many shops for one account")

    country = ctx.settings.default_country_code
    contact = _phone(data.contact_phone, "contact_phone", country)
    whatsapp = _phone(data.whatsapp_phone, "whatsapp_phone", country)
    if data.location:
        _check_location(data.location.lat, data.location.lng, country)
    area_id = await _resolve_area(
        session,
        data.admin_area_id,
        data.location.lat if data.location else None,
        data.location.lng if data.location else None,
    )
    await catalog.require_active(session, data.category_ids)

    plan_id = await billing.default_plan_id(session)
    await billing.require_below(
        session,
        plan_id=plan_id,
        capability="shop.categories_max",
        current=len(set(data.category_ids)) - 1,
    )
    await billing.require_below(
        session,
        plan_id=plan_id,
        capability="shop.photos_max",
        current=len(set(data.photo_media_ids)) - 1,
    )
    wanted = [m for m in (data.logo_media_id, data.cover_media_id, *data.photo_media_ids) if m]
    purposes = {
        **({data.logo_media_id: {"shop_logo"}} if data.logo_media_id else {}),
        **({data.cover_media_id: {"shop_cover"}} if data.cover_media_id else {}),
        **{m: {"shop_photo"} for m in data.photo_media_ids},
    }
    assets = await media.ready_owned_assets(
        session, ids=wanted, user_id=user_id, purposes={"shop_logo", "shop_cover", "shop_photo"}
    )
    for mid, allowed in purposes.items():
        if assets[mid].purpose not in allowed:
            raise _problems(("media", "media.wrong_purpose"))

    biz = Business(
        id=uuid7(),
        slug=slug,
        public_code=new_public_code(),
        name=data.name,
        description=data.description,
        lang=data.lang,
        country_code=country,
        admin_area_id=area_id,
        address_hint=data.address_hint,
        lat=data.location.lat if data.location else None,
        lng=data.location.lng if data.location else None,
        contact_phone=contact,
        whatsapp_phone=whatsapp,
        plan_id=plan_id,
        logo_media_id=data.logo_media_id,
        cover_media_id=data.cover_media_id,
        created_by_user_id=user_id,
    )
    try:
        async with session.begin_nested():
            session.add(biz)
            await session.flush()
            await repo.claim_slug(session, slug=slug, business_id=biz.id)
    except IntegrityError as exc:
        if "uq_businesses_slug" in str(exc.orig) or "business_slugs" in str(exc.orig):
            raise AppError(
                "business.slug_taken", status=409, title="That address is already taken"
            ) from exc
        raise

    # From here on we act *as the new business*: RLS now allows writing its child rows.
    await set_rls_context(session, user_id=user_id, business_id=biz.id)
    if not as_agent:
        session.add(Membership(business_id=biz.id, user_id=user_id, role="owner"))
    await session.flush()
    await repo.replace_categories(session, biz.id, data.category_ids)
    await repo.replace_hours(session, biz.id, _hours(biz.id, data.hours))
    await repo.replace_photos(session, biz.id, data.photo_media_ids)
    await indexing.reindex(session, biz)
    if not as_agent:
        await verification.maybe_award_basic(session, biz)
    await audit.record(
        session,
        action="business.created",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
        meta={"slug": slug, "area": str(data.admin_area_id)},
    )
    return biz


async def update_business(
    session: AsyncSession,
    ctx: BusinessContext,
    *,
    user_id: UUID,
    business_id: UUID,
    data: BusinessUpdateIn,
    ip_hash: str | None,
) -> Business:
    biz = await repo.get_business(session, business_id, lock=True)
    if biz is None:
        raise NotFound("business.not_found")
    sent = data.model_fields_set
    country = biz.country_code
    old_name = biz.name

    if "name" in sent and data.name is not None:
        biz.name = data.name.strip()
    if "lang" in sent and data.lang is not None:
        biz.lang = data.lang
    if "description" in sent:
        biz.description = (data.description or "").strip() or None
    if "address_hint" in sent:
        biz.address_hint = (data.address_hint or "").strip() or None
    if "contact_phone" in sent:
        biz.contact_phone = _phone(data.contact_phone, "contact_phone", country)
    if "whatsapp_phone" in sent:
        biz.whatsapp_phone = _phone(data.whatsapp_phone, "whatsapp_phone", country)
    if "admin_area_id" in sent and data.admin_area_id is not None:
        await _validate_area(session, data.admin_area_id)
        biz.admin_area_id = data.admin_area_id
    if "location" in sent:
        if data.location is None:
            biz.lat = biz.lng = None
        else:
            _check_location(data.location.lat, data.location.lng, country)
            biz.lat, biz.lng = data.location.lat, data.location.lng
    if "location" in sent or "admin_area_id" in sent:
        biz.admin_area_id = await _resolve_area(session, biz.admin_area_id, biz.lat, biz.lng)

    plan_id = biz.plan_id
    if "category_ids" in sent and data.category_ids is not None:
        await catalog.require_active(session, data.category_ids)
        await billing.require_below(
            session,
            plan_id=plan_id,
            capability="shop.categories_max",
            current=len(set(data.category_ids)) - 1,
        )
        await repo.replace_categories(session, biz.id, data.category_ids)

    # Media already attached stays valid (it may have been uploaded by another member); only
    # *new* references must be ready assets of the acting user with the right purpose.
    attached = {
        m
        for m in (
            biz.logo_media_id,
            biz.cover_media_id,
            *[p.media_id for p in await repo.photos_of(session, biz.id)],
        )
        if m
    }

    async def _check(ids: list[UUID], purpose: str) -> None:
        fresh = [i for i in ids if i not in attached]
        if fresh:
            got = await media.ready_owned_assets(
                session, ids=fresh, user_id=user_id, purposes={purpose}
            )
            assert len(got) == len(fresh)

    if "logo_media_id" in sent:
        await _check([data.logo_media_id] if data.logo_media_id else [], "shop_logo")
        biz.logo_media_id = data.logo_media_id
    if "cover_media_id" in sent:
        await _check([data.cover_media_id] if data.cover_media_id else [], "shop_cover")
        biz.cover_media_id = data.cover_media_id
    if "photo_media_ids" in sent and data.photo_media_ids is not None:
        await billing.require_below(
            session,
            plan_id=plan_id,
            capability="shop.photos_max",
            current=len(set(data.photo_media_ids)) - 1,
        )
        await _check(data.photo_media_ids, "shop_photo")
        await repo.replace_photos(session, biz.id, data.photo_media_ids)

    await session.flush()
    await indexing.reindex(session, biz)
    if not await repo.is_agent_unclaimed(session, biz.id):
        await verification.maybe_award_basic(session, biz)
    if biz.name != old_name:  # item search text includes the shop name
        await catalog.reindex_business_items(session, business_id=biz.id, shop_name=biz.name)
    await audit.record(
        session,
        action="business.updated",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
        meta={"fields": sorted(sent)},
    )
    return biz


async def replace_hours(
    session: AsyncSession, *, user_id: UUID, business_id: UUID, hours: list[HourIn]
) -> None:
    await repo.replace_hours(session, business_id, _hours(business_id, hours))
    await audit.record(
        session,
        action="business.hours_replaced",
        entity_type="business",
        entity_id=business_id,
        actor_user_id=user_id,
    )


def require_roles(role: str, *allowed: str) -> None:
    if role not in allowed:
        raise Forbidden("business.role_required")


SLUG_CHANGE_WINDOW = timedelta(days=7)


def slug_change_allowed(biz: Business, now: datetime) -> bool:
    """One free change, only while nothing is printed yet: until the QR kit is first requested
    or 7 days after creation, whichever comes first (ADR-0019)."""
    return (
        biz.slug_changed_at is None
        and biz.qr_kit_requested_at is None
        and now < biz.created_at + SLUG_CHANGE_WINDOW
    )


async def _claim_new_slug(session: AsyncSession, biz: Business, new_slug: str) -> None:
    try:
        async with session.begin_nested():
            await repo.claim_slug(session, slug=new_slug, business_id=biz.id)
            biz.slug = new_slug
            await session.flush()
    except IntegrityError as exc:
        if "business_slugs" in str(exc.orig) or "uq_businesses_slug" in str(exc.orig):
            raise AppError(
                "business.slug_taken", status=409, title="That address is already taken"
            ) from exc
        raise


async def change_slug(
    session: AsyncSession,
    *,
    user_id: UUID,
    business_id: UUID,
    new_slug: str,
    now: datetime,
    ip_hash: str | None,
) -> Business:
    """Owner-initiated change inside the window. The OLD address stays claimed forever and keeps
    redirecting to the shop, so nothing already shared or printed breaks."""
    biz = await repo.get_business(session, business_id, lock=True)
    if biz is None:
        raise NotFound("business.not_found")
    if not slug_change_allowed(biz, now):
        raise AppError(
            "business.slug_locked", status=403, title="The address can no longer be changed here"
        )
    slug = normalise_slug(new_slug)
    if slug == biz.slug:
        raise _problems(("slug", "slug.unchanged"))
    if problem := await _slug_problem(session, slug):
        raise _problems(("slug", problem))
    old = biz.slug
    await _claim_new_slug(session, biz, slug)
    biz.slug_changed_at = now
    await audit.record(
        session,
        action="business.slug_changed",
        entity_type="business",
        entity_id=biz.id,
        actor_user_id=user_id,
        ip_hash=ip_hash,
        meta={"from": old, "to": slug, "by": "owner"},
    )
    return biz


async def admin_change_slug(
    session: AsyncSession, *, business_id: UUID, new_slug: str, actor_note: str, now: datetime
) -> Business:
    """Support/admin change outside the window (runs with the admin DB role; the old address keeps
    redirecting). Skips eligibility but NOT the slug rules."""
    biz = await repo.get_business(session, business_id, lock=True)
    if biz is None:
        raise NotFound("business.not_found")
    slug = normalise_slug(new_slug)
    if problem := await _slug_problem(session, slug):
        raise _problems(("slug", problem))
    old = biz.slug
    await _claim_new_slug(session, biz, slug)
    biz.slug_changed_at = now
    await audit.record(
        session,
        action="business.slug_changed",
        entity_type="business",
        entity_id=biz.id,
        actor_type="admin",
        meta={"from": old, "to": slug, "by": "admin", "note": actor_note[:200]},
    )
    return biz
