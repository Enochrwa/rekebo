"""Sprint 8 (S8-02): the Technician Passport is owned by the person, built from real jobs, and
shows nothing about customers."""

import pytest
from sqlalchemy import text

from tests.conftest import auth, sign_in
from tests.s3 import category_id, staff_sign_in
from tests.tickets.test_journey import add_photo, advance, approved_ticket, shop_get

pytestmark = pytest.mark.db


async def finish(env, tokens, shop, guest_h, worker, ticket_id):  # type: ignore[no-untyped-def]
    await advance(env, tokens, shop, ticket_id, "received", "diagnosed", "repaired", "tested")
    await add_photo(env, tokens, shop, ticket_id)
    await advance(env, tokens, shop, ticket_id, "ready")
    done = await env.client.post(f"/v1/me/tickets/{ticket_id}/confirm-collection", headers=guest_h)
    assert done.status_code == 200, done.text
    await worker.drain()


async def test_profile_starts_hidden_and_jobs_cannot_be_typed_in(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, guest_h, phone, worker, ticket = await approved_ticket(env)
    tech = await sign_in(env)
    tech_id = tech["user"]["id"]
    skill = await category_id(env, "smartphones")

    empty = await env.client.get("/v1/me/technician-profile", headers=auth(tech))
    assert empty.json() == {"profile": None, "preview": None}

    made = await env.client.put(
        "/v1/me/technician-profile",
        json={
            "display_name": "Jean Claude",
            "headline": "Phone screens and batteries",
            "skill_category_ids": [skill],
            "languages": ["rw", "fr"],
            "started_year": 2016,
            "show_shops": True,
        },
        headers=auth(tech),
    )
    assert made.status_code == 200, made.text
    profile = made.json()
    assert profile["visibility"] == "hidden" and profile["public_url"].endswith(
        profile["public_code"]
    )
    code = profile["public_code"]

    # hidden: the world gets a plain 404, and the person still sees their own preview
    assert (await env.client.get(f"/v1/public/t/{code}")).status_code == 404
    mine = (await env.client.get("/v1/me/technician-profile", headers=auth(tech))).json()
    assert mine["preview"]["jobs"]["total"] == 0 and mine["preview"]["skills"]

    # the shop assigns the job to this person; they are a member of the shop
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO memberships (id, business_id, user_id, role) "
                "VALUES (gen_random_uuid(), :b, :u, 'technician')"
            ),
            {"b": shop["id"], "u": tech_id},
        )
    assign = await env.client.post(
        f"/v1/businesses/{shop['id']}/tickets/{ticket['id']}/assign",
        json={"technician_user_id": tech_id},
        headers={
            **auth(tokens),
            "If-Match": (await shop_get(env, tokens, shop, ticket["id"])).headers["ETag"],
        },
    )
    assert assign.status_code == 200, assign.text
    await finish(env, tokens, shop, guest_h, worker, ticket["id"])

    public = await env.client.put(
        "/v1/me/technician-profile",
        json={
            **{
                k: profile[k]
                for k in (
                    "display_name",
                    "headline",
                    "bio",
                    "languages",
                    "started_year",
                    "show_shops",
                )
            },
            "skill_category_ids": [skill],
            "visibility": "public",
        },
        headers=auth(tech),
    )
    assert public.status_code == 200
    page = await env.client.get(f"/v1/public/t/{code}")
    assert page.status_code == 200, page.text
    body = page.json()
    assert body["jobs"]["total"] == 1 and body["jobs"]["confirmed"] == 1
    assert body["jobs"]["truth_label"] == "measured" and body["jobs"]["shops"] == 1
    assert body["jobs"]["by_category"][0]["count"] == 1
    assert body["rating"] is None  # one review says nothing, so no average is shown
    assert body["shops"][0]["name"] == shop["name"]
    # nothing about the customer or the money
    assert (
        phone not in page.text and "total_amount" not in page.text and "customer" not in page.text
    )
    assert page.headers["x-robots-tag"] == "noindex"


async def test_credentials_are_reported_until_staff_inspect_them(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env()
    tech = await sign_in(env)
    await env.client.put(
        "/v1/me/technician-profile",
        json={"display_name": "Aline Uwase", "visibility": "public"},
        headers=auth(tech),
    )
    code = (await env.client.get("/v1/me/technician-profile", headers=auth(tech))).json()[
        "profile"
    ]["public_code"]
    one = await env.client.post(
        "/v1/me/technician-profile/credentials",
        json={
            "kind": "certificate",
            "title": "Mobile repair level 2",
            "issuer": "IPRC Kigali",
            "year": 2021,
        },
        headers=auth(tech),
    )
    two = await env.client.post(
        "/v1/me/technician-profile/credentials",
        json={"kind": "training", "title": "Board-level soldering"},
        headers=auth(tech),
    )
    assert one.status_code == two.status_code == 201
    assert one.json()["status"] == "reported" and one.json()["truth_label"] == "reported"

    # a customer or another technician cannot reach the staff queue
    assert (
        await env.client.get("/v1/admin/technicians/credentials", headers=auth(tech))
    ).status_code == 403

    staff = await staff_sign_in(env, admin_engine, "moderator")
    queue = await env.client.get("/v1/admin/technicians/credentials", headers=auth(staff))
    assert queue.status_code == 200
    ids = {i["credential"]["id"]: i for i in queue.json()["items"]}
    assert {one.json()["id"], two.json()["id"]} <= set(ids)
    ok = await env.client.post(
        f"/v1/admin/technicians/credentials/{one.json()['id']}/review",
        json={"verdict": "verify", "note": "Saw the certificate"},
        headers=auth(staff),
    )
    no = await env.client.post(
        f"/v1/admin/technicians/credentials/{two.json()['id']}/review",
        json={"verdict": "reject", "note": "Not readable"},
        headers=auth(staff),
    )
    assert ok.json()["truth_label"] == "inspected" and no.json()["status"] == "rejected"
    again = await env.client.post(
        f"/v1/admin/technicians/credentials/{one.json()['id']}/review",
        json={"verdict": "reject"},
        headers=auth(staff),
    )
    assert again.status_code == 409

    shown = (await env.client.get(f"/v1/public/t/{code}")).json()["credentials"]
    assert [c["title"] for c in shown] == ["Mobile repair level 2"]
    assert shown[0]["truth_label"] == "inspected"
    # the audit trail says who looked
    async with admin_engine.connect() as conn:
        n = (
            await conn.execute(
                text(
                    "SELECT count(*) FROM audit_log WHERE action LIKE 'technician.credential_%' "
                    "AND entity_id IN (CAST(:a AS uuid), CAST(:b AS uuid))"
                ),
                {"a": one.json()["id"], "b": two.json()["id"]},
            )
        ).scalar_one()
    assert n == 2


async def test_a_shop_can_only_endorse_its_own_team(make_env, admin_engine) -> None:  # type: ignore[no-untyped-def]
    env = await make_env(request_fanout_size=500, otp_ip_limit=100)
    tokens, shop, _guest, _phone, _worker, _ticket = await approved_ticket(env)
    tech = await sign_in(env)
    stranger = await sign_in(env)
    for who, name in ((tech, "Eric Habimana"), (stranger, "Not On Team")):
        r = await env.client.put(
            "/v1/me/technician-profile",
            json={"display_name": name, "visibility": "public", "show_shops": True},
            headers=auth(who),
        )
        assert r.status_code == 200
    codes = {}
    for who in (tech, stranger):
        codes[who["phone"]] = (
            await env.client.get("/v1/me/technician-profile", headers=auth(who))
        ).json()["profile"]["public_code"]
    async with admin_engine.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO memberships (id, business_id, user_id, role) VALUES (gen_random_uuid(), :b, :u, 'technician')"
            ),
            {"b": shop["id"], "u": tech["user"]["id"]},
        )
    base = f"/v1/businesses/{shop['id']}/technicians"
    nope = await env.client.post(
        base, json={"code": codes[stranger["phone"]]}, headers=auth(tokens)
    )
    assert nope.status_code == 422 and nope.json()["code"] == "technician.not_on_team"
    yes = await env.client.post(base, json={"code": codes[tech["phone"]]}, headers=auth(tokens))
    assert yes.status_code == 201, yes.text
    again = await env.client.post(base, json={"code": codes[tech["phone"]]}, headers=auth(tokens))
    assert again.json()["id"] == yes.json()["id"]  # endorsing twice changes nothing

    page = (await env.client.get(f"/v1/public/t/{codes[tech['phone']]}")).json()
    assert [e["shop"]["name"] for e in page["endorsements"]] == [shop["name"]]
    # the technician cannot endorse themselves into a shop; only managers use this route
    denied = await env.client.post(base, json={"code": codes[tech["phone"]]}, headers=auth(tech))
    assert denied.status_code == 403

    gone = await env.client.delete(f"{base}/{yes.json()['id']}", headers=auth(tokens))
    assert gone.status_code == 204
    page = (await env.client.get(f"/v1/public/t/{codes[tech['phone']]}")).json()
    assert page["endorsements"] == []
