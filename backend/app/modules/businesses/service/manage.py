"""Create and update businesses (S2-05)."""

import secrets
from datetime import datetime, time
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
from app.modules.businesses.reserved_slugs import normalise_slug, slug_problem
from app.modules.businesses.schemas import BusinessCreateIn, BusinessUpdateIn, HourIn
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


async def slug_status(session: AsyncSession, raw: str) -> tuple[str, str | None]:
    slug = normalise_slug(raw)
    problem = slug_problem(slug)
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


async def create_business(
    session: AsyncSession,
    ctx: BusinessContext,
    *,
    user_id: UUID,
    data: BusinessCreateIn,
    now: datetime,
    ip_hash: str | None,
) -> Business:
    slug = normalise_slug(data.slug)
    if problem := slug_problem(slug):
        raise _problems(("slug", problem))
    if await repo.count_owned_by(session, user_id) >= ctx.settings.max_businesses_per_user:
        raise AppError("business.limit_reached", status=403, title="Too many shops for one account")

    country = ctx.settings.default_country_code
    contact = _phone(data.contact_phone, "contact_phone", country)
    whatsapp = _phone(data.whatsapp_phone, "whatsapp_phone", country)
    if data.location:
        _check_location(data.location.lat, data.location.lng, country)
    await _validate_area(session, data.admin_area_id)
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
        admin_area_id=data.admin_area_id,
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
    session.add(Membership(business_id=biz.id, user_id=user_id, role="owner"))
    await session.flush()
    await repo.replace_categories(session, biz.id, data.category_ids)
    await repo.replace_hours(session, biz.id, _hours(biz.id, data.hours))
    await repo.replace_photos(session, biz.id, data.photo_media_ids)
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
