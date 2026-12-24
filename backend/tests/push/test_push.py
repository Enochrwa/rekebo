"""S9-04: phones register, in-app notifications nudge them (generic words, correct route), the
person's switches and quiet hours apply, dead tokens are dropped, erasure removes tokens."""

from datetime import timedelta
from uuid import UUID, uuid4

from app.core import clock
from app.core.config import get_settings
from app.db.rls import system_context
from app.db.session import get_sessionmaker
from app.modules.notifications import service as notifications
from app.modules.push.service import copy
from app.modules.push.service.routes import path_for
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import Env, auth, sign_in
from tests.s4 import Worker, at_daytime


def tok() -> str:
    return f"ExponentPushToken[{uuid4().hex}]"


def body(token: str, locale: str = "en") -> dict:  # type: ignore[type-arg]
    return {"token": token, "platform": "android", "app_version": "1.2.0", "locale": locale}


async def notify(user_id: str, kind: str, **ids: str) -> None:
    sessions = get_sessionmaker()
    async with sessions() as session, session.begin(), system_context(session):
        await notifications.notify_in_app(
            session,
            user_id=UUID(user_id),
            kind=kind,
            params={**ids, "shop": "Kigali Fix", "amount": "45000"},
            dedupe_key=f"t:{uuid4()}",
        )


async def register(env: Env, tokens: dict, token: str, locale: str = "en") -> dict:  # type: ignore[type-arg]
    r = await env.client.post("/v1/me/push-tokens", json=body(token, locale), headers=auth(tokens))
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_paths_are_built_from_ids_only() -> None:
    rid, bid, cid = "r1", "b1", "c1"
    assert path_for("quote.received", {"request_id": rid}) == "/requests/r1"
    assert path_for("request.new", {"request_id": rid, "business_id": bid}) == "/biz/b1/requests/r1"
    assert path_for("message.new", {"conversation_id": cid}) == "/messages/c1"
    assert (
        path_for("message.new", {"conversation_id": cid, "business_id": bid})
        == "/biz/b1/messages/c1"
    )
    assert path_for("dispute.update_for_customer", {"dispute_id": "d1"}) == "/dispute?id=d1"
    assert path_for("dispute.update_for_shop", {"dispute_id": "d1", "business_id": bid}) == (
        "/biz/b1/dispute?did=d1"
    )
    assert path_for("ticket.opened", {}) == "/repairs"
    assert path_for("privacy.export_ready", {}) == "/privacy"
    assert path_for("something.new", {}) == "/notices"
    # a hostile id never becomes part of a route
    assert path_for("quote.received", {"request_id": "../../x"}) == "/requests"


def test_words_are_generic_and_localised() -> None:
    for kind in ("request.new", "quote.received", "ticket.opened", "message.new", "dispute.x"):
        for lang in ("rw", "en", "fr"):
            title, text_ = copy.words(kind, lang)
            assert title and text_ and "{" not in text_
            assert not any(ch.isdigit() for ch in text_)
    assert copy.words("quote.received", "xx") == copy.words("quote.received", "rw")


async def test_register_is_idempotent_and_listed(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    tokens = await sign_in(env)
    t = tok()
    first = await register(env, tokens, t)
    again = await register(env, tokens, t, locale="fr")
    assert first["id"] == again["id"] and again["locale"] == "fr"
    mine = (await env.client.get("/v1/me/push-tokens", headers=auth(tokens))).json()
    assert [m["id"] for m in mine] == [first["id"]]
    assert "token" not in mine[0]
    r = await env.client.post(
        "/v1/me/push-tokens", json={**body(tok()), "platform": "web"}, headers=auth(tokens)
    )
    assert r.status_code == 422
    assert (await env.client.post("/v1/me/push-tokens", json=body(tok()))).status_code == 401


async def test_delete_removes_only_my_phone(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    mine, theirs = await sign_in(env), await sign_in(env)
    mine_row, theirs_row = await register(env, mine, tok()), await register(env, theirs, tok())
    r = await env.client.delete(f"/v1/me/push-tokens/{theirs_row['id']}", headers=auth(mine))
    assert r.status_code == 404
    r = await env.client.delete(f"/v1/me/push-tokens/{mine_row['id']}", headers=auth(mine))
    assert r.status_code == 204
    assert (await env.client.get("/v1/me/push-tokens", headers=auth(mine))).json() == []
    assert len((await env.client.get("/v1/me/push-tokens", headers=auth(theirs))).json()) == 1


async def test_token_moves_to_the_person_holding_the_phone(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    before, after = await sign_in(env), await sign_in(env)
    t = tok()
    await register(env, before, t)
    await register(env, after, t)
    assert (await env.client.get("/v1/me/push-tokens", headers=auth(before))).json() == []
    assert len((await env.client.get("/v1/me/push-tokens", headers=auth(after))).json()) == 1


async def test_only_the_newest_ten_phones_stay_live(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    tokens = await sign_in(env)
    for _ in range(12):
        await register(env, tokens, tok())
    assert len((await env.client.get("/v1/me/push-tokens", headers=auth(tokens))).json()) == 10


async def test_in_app_notification_nudges_the_phone(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    at_daytime()
    worker = Worker(env)
    tokens = await sign_in(env)
    t = tok()
    await register(env, tokens, t, locale="fr")
    await notify(tokens["user"]["id"], "quote.received", request_id="abc123")
    await worker.drain()
    assert len(worker.push.sent) == 1
    message = worker.push.sent[0]
    assert message.token == t
    assert dict(message.data) == {"kind": "quote.received", "path": "/requests/abc123"}
    assert message.title == "Devis"
    blob = f"{message.title}{message.body}"
    assert "Kigali Fix" not in blob and "45000" not in blob


async def test_topic_switch_off_suppresses(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    at_daytime()
    worker = Worker(env)
    tokens = await sign_in(env)
    await register(env, tokens, tok())
    r = await env.client.put(
        "/v1/me/notification-preferences",
        json={"topics_off": ["quote_updates"]},
        headers=auth(tokens),
    )
    assert r.status_code == 200, r.text
    await notify(tokens["user"]["id"], "quote.received", request_id="abc123")
    await notify(tokens["user"]["id"], "ticket.opened")
    await worker.drain()
    assert [m.data["kind"] for m in worker.push.sent] == ["ticket.opened"]


async def test_quiet_hours_hold_until_morning(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    at_daytime()
    worker = Worker(env)
    tokens = await sign_in(env)
    await register(env, tokens, tok())
    clock.advance(timedelta(hours=13))  # 23:00 in Kigali
    await notify(tokens["user"]["id"], "ticket.opened")
    await worker.drain()
    assert worker.push.sent == []
    clock.advance(timedelta(hours=9))
    await worker.drain()
    assert len(worker.push.sent) == 1


async def test_dead_token_is_revoked(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    at_daytime()
    worker = Worker(env)
    tokens = await sign_in(env)
    dead, alive = tok(), tok()
    await register(env, tokens, dead)
    await register(env, tokens, alive)
    worker.push.gone.add(dead)
    await notify(tokens["user"]["id"], "ticket.opened")
    await worker.drain()
    assert len(worker.push.sent) == 1 and worker.push.sent[0].token == alive
    mine = (await env.client.get("/v1/me/push-tokens", headers=auth(tokens))).json()
    assert len(mine) == 1


async def test_provider_outage_retries_later(make_env) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    at_daytime()
    worker = Worker(env)
    tokens = await sign_in(env)
    await register(env, tokens, tok())
    worker.push.fail = True
    await notify(tokens["user"]["id"], "ticket.opened")
    await worker.drain()
    assert worker.push.sent == []
    worker.push.fail = False
    clock.advance(timedelta(minutes=5))
    await worker.drain()
    assert len(worker.push.sent) == 1


async def test_tokens_are_private_to_their_owner(make_env, app_engine) -> None:  # type: ignore[no-untyped-def]
    env: Env = await make_env()
    mine, theirs = await sign_in(env), await sign_in(env)
    await register(env, mine, tok())
    async with AsyncSession(app_engine) as s, s.begin():
        await s.execute(
            text("SELECT set_config('app.user_id', :u, true)"), {"u": theirs["user"]["id"]}
        )
        assert (await s.execute(text("SELECT count(*) FROM push_tokens"))).scalar_one() == 0
        await s.execute(
            text("SELECT set_config('app.user_id', :u, true)"), {"u": mine["user"]["id"]}
        )
        assert (await s.execute(text("SELECT count(*) FROM push_tokens"))).scalar_one() == 1


async def test_client_config_advertises_push(make_env, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("MOBILE_STORE_URL", "https://play.google.com/store/apps/details?id=x")
    get_settings.cache_clear()
    env: Env = await make_env()
    config = (await env.client.get("/v1/meta/client-config")).json()
    assert config["flags"]["push"] is True and config["flags"]["outbox"] is True
    assert config["store_url"].startswith("https://play.google.com/")


async def test_client_config_cache_reset() -> None:
    get_settings.cache_clear()


def test_part_request_alerts_open_the_right_side() -> None:
    bid = "0190a0a0-0000-7000-8000-000000000001"
    assert path_for("partreq.new", {"business_id": bid}) == f"/biz/{bid}/part-asks"
    assert path_for("partorder.held", {"business_id": bid}) == f"/biz/{bid}/part-orders"
