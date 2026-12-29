"""Sprint 21: organisations, spreadsheet import, group quotes and department reports."""

import random
from datetime import timedelta

import pytest
from app.core import clock
from app.db.rls import system_context
from app.db.session import get_sessionmaker
from app.modules.privacy import service as privacy
from app.workers import fleet as flows
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.marketplace.test_listings import key
from tests.s3 import category_id, lookups, shop_at, staff_sign_in

pytestmark = pytest.mark.db


# Shops made here are verified, so they would outrank other tests' shops. Requests reach shops
# by distance and then across the province, so these stay in the South, away from Kigali and
# from any district where another test expects to find nobody.
QUIET_DISTRICTS = ("HUYE", "NYAMAGABE", "NYARUGURU", "GISAGARA", "NYANZA")
QUIET_POINT = {"lat": -2.6, "lng": 29.74}


async def _verify_shop(admin_engine, shop):  # type: ignore[no-untyped-def]
    async with admin_engine.begin() as conn:
        await conn.execute(
            text("UPDATE businesses SET verification_tier = 'verified' WHERE id = :i"),
            {"i": shop["id"]},
        )


async def _district(env, name: str = "GASABO"):  # type: ignore[no-untyped-def]
    areas = (await lookups(env))["areas"]
    return next(a["id"] for a in areas if a["code"].endswith(name))


async def _quiet_district(env):  # type: ignore[no-untyped-def]
    """A district no other test uses: verified shops left here must not answer their requests."""
    return random.choice(QUIET_DISTRICTS)


async def _shop_in(env, district: str):  # type: ignore[no-untyped-def]
    tokens = await sign_in(env)
    phones = await category_id(env, "smartphones")
    shop = await shop_at(env, tokens, **QUIET_POINT, district=district, category_ids=[phones])
    return tokens, shop


async def _call(env, tokens, method, path, **kwargs):  # type: ignore[no-untyped-def]
    headers = {**auth(tokens), **kwargs.pop("headers", {})}
    return await env.client.request(method, f"/v1{path}", headers=headers, **kwargs)


async def _org(env, tokens, **over):  # type: ignore[no-untyped-def]
    body = {
        "name": "Groupe Scolaire Kimironko",
        "kind": "school",
        "district_id": await _district(env),
        "contact_phone": "0788000111",
        **over,
    }
    made = await _call(env, tokens, "POST", "/organizations", json=body, headers=key())
    assert made.status_code == 201, made.text
    return made.json()


def _row(tag: str, serial: str = "", **over):  # type: ignore[no-untyped-def]
    return {
        "category": "smartphones",
        "brand": "Tecno",
        "model": "Spark",
        "serial": serial,
        "asset_tag": tag,
        "department": "ICT lab",
        **over,
    }


async def _import(env, tokens, org, rows, **over):  # type: ignore[no-untyped-def]
    r = await _call(
        env,
        tokens,
        "POST",
        f"/organizations/{org['id']}/imports",
        json={"rows": rows, **over},
        headers=key(),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _devices(env, tokens, org, query=""):  # type: ignore[no-untyped-def]
    r = await _call(env, tokens, "GET", f"/organizations/{org['id']}/devices?lang=en{query}")
    assert r.status_code == 200, r.text
    return r.json()


async def _kinds(env, tokens):  # type: ignore[no-untyped-def]
    page = (await _call(env, tokens, "GET", "/me/notifications")).json()
    return [n["kind"] for n in page["items"]]


async def _sweep(env):  # type: ignore[no-untyped-def]
    async with get_sessionmaker()() as s, s.begin(), system_context(s):
        return await flows.sweep(
            s,
            env.client._transport.app.state.devices,
            now=clock.utcnow(),  # type: ignore[attr-defined]
        )


async def test_members_roles_and_privacy_of_the_organisation(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    head = await sign_in(env)
    teacher = await sign_in(env)
    stranger = await sign_in(env)
    org = await _org(env, head)
    assert org["my_role"] == "admin" and not org["verified"]
    assert (org["device_limit"], org["max_devices_per_request"]) == (100, 20)
    base = f"/organizations/{org['id']}"

    hidden = await _call(env, stranger, "GET", base)
    assert hidden.status_code == 404 and hidden.json()["code"] == "fleet.not_found"

    invited = await _call(
        env,
        head,
        "POST",
        f"{base}/invitations",
        json={"phone": teacher["phone"], "role": "viewer"},
    )
    assert invited.status_code == 204, invited.text
    assert "fleet.invited" in await _kinds(env, teacher)
    (mine,) = (await _call(env, teacher, "GET", "/me/organization-invitations")).json()
    assert mine["organisation_name"] == org["name"]
    # Somebody else cannot take it.
    taken = await _call(env, stranger, "POST", f"/me/organization-invitations/{mine['id']}/accept")
    assert taken.status_code == 404
    accepted = await _call(
        env, teacher, "POST", f"/me/organization-invitations/{mine['id']}/accept"
    )
    assert accepted.status_code == 204, accepted.text

    people = (await _call(env, teacher, "GET", f"{base}/members")).json()
    assert sorted(p["role"] for p in people) == ["admin", "viewer"]
    assert head["phone"] not in str(people)
    # A viewer reads and changes nothing.
    refused = await _call(env, teacher, "POST", f"{base}/departments", json={"name": "Library"})
    assert refused.status_code == 403 and refused.json()["code"] == "fleet.role_required"

    admin_id = next(p["user_id"] for p in people if p["role"] == "admin")
    last = await _call(env, head, "DELETE", f"{base}/members/{admin_id}")
    assert last.json()["code"] == "fleet.last_admin"
    async with get_sessionmaker()() as s, s.begin():
        from uuid import UUID

        assert "sole_organisation_admin" in await privacy.blockers(s, UUID(admin_id))

    made = await _call(env, head, "POST", f"{base}/departments", json={"name": "Library"})
    assert made.status_code == 201
    twice = await _call(env, head, "POST", f"{base}/departments", json={"name": "library"})
    assert twice.json()["code"] == "fleet.department_exists"

    closed = await _call(env, head, "POST", f"{base}/close")
    assert closed.status_code == 204, closed.text
    late = await _call(env, head, "POST", f"{base}/departments", json={"name": "Office"})
    assert late.json()["code"] == "fleet.closed"


async def test_spreadsheet_import_checks_first_and_keeps_nothing_on_errors(make_env) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    head = await sign_in(env)
    org = await _org(env, head)
    rows = [
        _row("LAB-1", "SN-AAA-001", price="120,000", acquired_on="31/01/2026"),
        _row("LAB-2", "SN-AAA-002"),
        _row("LAB-1", "SN-AAA-003"),
        _row("LAB-4", "SN-AAA-004", category="spaceship"),
        _row("LAB-5", "SN-AAA-002"),
        _row("LAB-6", "SN-AAA-006", acquired_on="yesterday"),
    ]
    preview = await _import(env, head, org, rows)
    assert preview["dry_run"] and preview["created"] == 2
    assert preview["departments_added"] == ["ICT lab"]
    assert {(e["row"], e["code"]) for e in preview["errors"]} == {
        (3, "fleet.asset_tag_used"),
        (4, "fleet.category_unknown"),
        (5, "fleet.row_duplicate"),
        (6, "fleet.date_invalid"),
    }
    assert (await _devices(env, head, org))["total"] == 0

    refused = await _import(env, head, org, rows, dry_run=False)
    assert refused["created"] == 0 and refused["errors"]
    assert (await _devices(env, head, org))["total"] == 0

    done = await _import(env, head, org, rows, dry_run=False, skip_invalid=True)
    assert done["created"] == 2
    held = await _devices(env, head, org)
    assert held["total"] == 2
    first = next(d for d in held["items"] if d["asset_tag"] == "LAB-1")
    assert first["price_amount"] == 120_000 and first["acquired_on"] == "2026-01-31"
    assert "SN-AAA" not in str(held)

    again = await _import(env, head, org, rows[:2], dry_run=False, skip_invalid=True)
    assert again["created"] == 0 and len(again["errors"]) == 2
    searched = await _devices(env, head, org, "&q=lab-2")
    assert [d["asset_tag"] for d in searched["items"]] == ["LAB-2"]


async def test_group_quote_from_request_to_passport_and_report(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    head = await sign_in(env)
    district = await _quiet_district(env)
    org = await _org(env, head, district_id=await _district(env, district))
    base = f"/organizations/{org['id']}"
    await _import(
        env,
        head,
        org,
        [_row(f"T-{n}", f"SN-GRP-{n}", custodian="Room 3") for n in range(1, 4)],
        dry_run=False,
    )
    held = (await _devices(env, head, org))["items"]
    seller, shop = await _shop_in(env, district)
    rival, rival_shop = await _shop_in(env, district)
    await _verify_shop(admin_engine, shop)
    board = f"/businesses/{rival_shop['id']}/fleet-requests"

    body = {
        "title": "Lab phones",
        "lines": [{"device_id": d["id"], "problem": "Cracked screen"} for d in held],
    }
    made = await _call(env, head, "POST", f"{base}/requests?lang=en", json=body, headers=key())
    assert made.status_code == 201, made.text
    request = made.json()
    lines = [line["id"] for line in request["lines"]]
    second = await _call(env, head, "POST", f"{base}/requests", json=body, headers=key())
    assert second.json()["code"] == "fleet.too_many_requests"
    busy = await _call(env, head, "POST", f"{base}/devices/{held[0]['id']}/transfer")
    assert busy.json()["code"] == "fleet.device_in_request"
    assert "fleet.shop_new" in await _kinds(env, seller)

    # An unverified shop sees nothing and cannot quote.
    closed = (await _call(env, rival, "GET", board)).json()
    assert closed == {"items": [], "next_cursor": None, "can_quote": False}
    quote = {"lines": [{"line_id": i, "amount": 20_000} for i in lines], "days": 5}
    refused = await _call(env, rival, "PUT", f"{board}/{request['id']}/quote", json=quote)
    assert refused.json()["code"] == "fleet.verification_required"
    await _verify_shop(admin_engine, rival_shop)

    shop_base = f"/businesses/{shop['id']}/fleet-requests/{request['id']}"
    seen = (await _call(env, seller, "GET", f"{shop_base}?lang=en")).json()
    assert seen["organisation_name"] is None and seen["organisation_phone"] is None
    for private in ("SN-GRP", "Room 3", "T-1", org["name"], held[0]["id"]):
        assert private not in str(seen)

    partial = {"lines": quote["lines"][:1], "days": 5}
    missing = await _call(env, seller, "PUT", f"{shop_base}/quote", json=partial)
    assert missing.json()["code"] == "fleet.quote_incomplete"
    mine = {
        "lines": [
            {"line_id": lines[0], "amount": 30_000},
            {"line_id": lines[1], "amount": 25_000},
            {"line_id": lines[2], "amount": None},
        ],
        "days": 4,
        "warranty_days": 90,
    }
    offered = await _call(env, seller, "PUT", f"{shop_base}/quote", json=mine)
    assert offered.status_code == 200, offered.text
    assert offered.json()["my_quote"]["total"] == 55_000
    await _call(env, rival, "PUT", f"{board}/{request['id']}/quote", json=quote)
    assert "fleet.quote_new" in await _kinds(env, head)

    detail = (await _call(env, head, "GET", f"{base}/requests/{request['id']}?lang=en")).json()
    assert [q["total"] for q in detail["quotes"]] == [55_000, 60_000]
    chosen = detail["quotes"][0]
    awarded = await _call(
        env,
        head,
        "POST",
        f"{base}/requests/{request['id']}/quotes/{chosen['id']}/award?lang=en",
    )
    assert awarded.status_code == 200, awarded.text
    assert [x["status"] for x in awarded.json()["lines"]] == ["pending", "pending", "cancelled"]
    assert "fleet.shop_awarded" in await _kinds(env, seller)
    assert "fleet.shop_closed" in await _kinds(env, rival)
    won = (await _call(env, seller, "GET", f"{shop_base}?lang=en")).json()
    assert won["organisation_name"] == org["name"] and won["organisation_phone"] == "+250788000111"
    # The shop that lost still sees neither name nor number.
    lost = (await _call(env, rival, "GET", f"{board}/{request['id']}")).json()
    assert lost["organisation_name"] is None
    not_mine = await _call(
        env, rival, "POST", f"{board}/{request['id']}/lines/{lines[0]}", json={"outcome": "done"}
    )
    assert not_mine.status_code == 404

    for line_id in lines[:2]:
        reported = await _call(
            env, seller, "POST", f"{shop_base}/lines/{line_id}", json={"outcome": "done"}
        )
        assert reported.status_code == 200, reported.text
    stuck = await _call(env, head, "POST", f"{base}/requests/{request['id']}/cancel")
    assert stuck.json()["code"] == "fleet.work_started"
    assert "fleet.line_done" in await _kinds(env, head)

    # The shop that lost does not follow the work.
    after_loss = (await _call(env, rival, "GET", f"{board}/{request['id']}")).json()
    assert {x["status"] for x in after_loss["lines"]} == {"pending"}
    confirm = f"{base}/requests/{request['id']}/confirm?lang=en"
    back = await _call(env, head, "POST", confirm, json={"line_ids": [lines[1]], "agree": False})
    assert back.json()["lines"][1]["status"] == "pending"
    ok = await _call(env, head, "POST", confirm, json={"line_ids": [lines[0]], "agree": True})
    assert ok.json()["lines"][0]["status"] == "confirmed" and ok.json()["status"] == "awarded"

    # The second is reported again and nobody answers: the sweep closes it after 14 days.
    await _call(env, seller, "POST", f"{shop_base}/lines/{lines[1]}", json={"outcome": "done"})
    clock.advance(timedelta(days=15))
    assert await _sweep(env) >= 1
    head = await sign_in(env, head["phone"])
    final = (await _call(env, head, "GET", f"{base}/requests/{request['id']}?lang=en")).json()
    assert final["status"] == "completed", final

    report = (await _call(env, head, "GET", f"{base}/report?lang=en")).json()
    assert report["total"]["devices"] == 3 and report["total"]["spend"] == 55_000
    assert report["total"]["repairs"] == 2
    ict = next(d for d in report["departments"] if d["name"] == "ICT lab")
    assert ict["spend"] == 55_000
    for kind in ("devices", "departments"):
        out = (await _call(env, head, "GET", f"{base}/export?kind={kind}&lang=en")).json()
        assert out["csv"].startswith(("asset_tag,", "department,"))
        assert "SN-GRP" not in out["csv"]

    repaired = next(d for d in (await _devices(env, head, org))["items"] if d["repairs"])
    public = (
        await env.client.get(f"/v1/public/p/{repaired['passport_code']}", params={"lang": "en"})
    ).json()
    assert "repaired" in str(public), public


async def test_requests_expire_and_devices_move_in_and_out(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(otp_ip_limit=200)
    head = await sign_in(env)
    person = await sign_in(env)
    org = await _org(env, head, name="=HYPERLINK(1) Clinic", kind="clinic")
    base = f"/organizations/{org['id']}"

    own = await _call(
        env,
        person,
        "POST",
        "/me/devices",
        json={"category_id": await category_id(env, "smartphones"), "brand": "Itel"},
    )
    code = (await _call(env, person, "POST", f"/me/devices/{own.json()['id']}/transfer")).json()
    taken = await _call(
        env, head, "POST", f"{base}/devices/receive", json={"code": code["code"], "asset_tag": "D1"}
    )
    assert taken.status_code == 201, taken.text
    gone = await _call(env, person, "GET", f"/me/devices/{own.json()['id']}")
    assert gone.status_code == 404
    device_id = taken.json()["id"]

    body = {"title": "One phone", "lines": [{"device_id": device_id, "problem": "Dead"}]}
    made = await _call(env, head, "POST", f"{base}/requests", json=body, headers=key())
    assert made.status_code == 201, made.text
    clock.advance(timedelta(days=15))
    await _sweep(env)
    head = await sign_in(env, head["phone"])
    person = await sign_in(env, person["phone"])
    after = (await _call(env, head, "GET", f"{base}/requests/{made.json()['id']}")).json()
    assert after["status"] == "expired"
    assert "fleet.expired" in await _kinds(env, head)

    release = await _call(env, head, "POST", f"{base}/devices/{device_id}/transfer")
    assert release.status_code == 200, release.text
    back = await _call(
        env, person, "POST", "/me/devices/transfers/accept", json={"code": release.json()["code"]}
    )
    assert back.status_code == 200, back.text
    assert (await _devices(env, head, org))["total"] == 0
    # The tag is free again for the next device.
    added = await _call(
        env,
        head,
        "POST",
        f"{base}/devices",
        json={"category_id": await category_id(env, "smartphones"), "asset_tag": "D1"},
        headers=key(),
    )
    assert added.status_code == 201, added.text
    thrown = await _call(
        env, head, "POST", f"{base}/devices/{added.json()['id']}/dispose", json={"reason": "lost"}
    )
    assert thrown.status_code == 204, thrown.text
    assert (await _devices(env, head, org, "&status=disposed"))["total"] == 1

    staff = await staff_sign_in(env, admin_engine, "admin")
    listed = (await _call(env, staff, "GET", "/admin/organizations?unverified=true")).json()
    assert org["id"] in [o["id"] for o in listed["items"]]
    checked = await _call(
        env,
        staff,
        "POST",
        f"/admin/organizations/{org['id']}/verification",
        json={"verified": True},
    )
    assert checked.status_code == 204, checked.text
    now_verified = (await _call(env, head, "GET", base)).json()
    assert now_verified["verified"] and now_verified["device_limit"] == 1000
    numbers = (await _call(env, staff, "GET", "/admin/fleet/numbers")).json()
    assert numbers["organisations"] >= 1 and numbers["devices"] >= 1
    plain = await _call(env, person, "GET", "/admin/organizations")
    assert plain.status_code == 403


async def test_a_quiet_shop_cannot_hold_devices_and_closing_keeps_none(  # type: ignore[no-untyped-def]
    make_env, admin_engine
) -> None:
    env = await make_env(otp_ip_limit=200)
    head = await sign_in(env)
    district = await _quiet_district(env)
    org = await _org(env, head, district_id=await _district(env, district))
    base = f"/organizations/{org['id']}"
    await _import(
        env, head, org, [_row(f"Q-{n}", f"SN-QT-{n}") for n in range(1, 3)], dry_run=False
    )
    held = (await _devices(env, head, org))["items"]
    seller, shop = await _shop_in(env, district)
    await _verify_shop(admin_engine, shop)
    body = {
        "title": "Two phones",
        "lines": [{"device_id": d["id"], "problem": "Cracked screen"} for d in held],
    }
    request = (await _call(env, head, "POST", f"{base}/requests", json=body, headers=key())).json()
    lines = [line["id"] for line in request["lines"]]
    shop_base = f"/businesses/{shop['id']}/fleet-requests/{request['id']}"
    quote = {"lines": [{"line_id": i, "amount": 10_000} for i in lines], "days": 3}
    await _call(env, seller, "PUT", f"{shop_base}/quote", json=quote)
    one = f"{base}/requests/{request['id']}"
    offered = (await _call(env, head, "GET", one)).json()["quotes"][0]
    awarded = await _call(env, head, "POST", f"{one}/quotes/{offered['id']}/award")
    assert awarded.status_code == 200, awarded.text

    await _call(env, seller, "POST", f"{shop_base}/lines/{lines[0]}", json={"outcome": "done"})
    await _call(env, head, "POST", f"{one}/confirm", json={"line_ids": [lines[0]], "agree": True})
    stopped = await _call(env, head, "POST", f"{one}/cancel")
    assert stopped.status_code == 200, stopped.text
    assert [x["status"] for x in stopped.json()["lines"]] == ["confirmed", "cancelled"]
    assert stopped.json()["status"] == "completed"

    early = await _call(env, head, "POST", f"{base}/close")
    assert early.json()["code"] == "fleet.devices_held"
