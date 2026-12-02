import httpx


async def test_health(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/meta/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert len(r.headers["x-request-id"]) >= 8


async def test_request_id_echo_and_rejects_garbage(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/meta/health", headers={"X-Request-Id": "abc12345-def"})
    assert r.headers["x-request-id"] == "abc12345-def"
    r = await client.get("/v1/meta/health", headers={"X-Request-Id": "bad id with spaces!!"})
    assert r.headers["x-request-id"] != "bad id with spaces!!"


async def test_client_config(client: httpx.AsyncClient) -> None:
    body = (await client.get("/v1/meta/client-config")).json()
    assert set(body["min_supported_version"]) == {"web", "mobile"}


async def test_not_found_is_problem_json(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/nope")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["code"] == "http.404"
    assert body["request_id"] == r.headers["x-request-id"]


async def test_openapi_is_served(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/openapi.json")
    assert r.status_code == 200
    assert "/v1/meta/health" in r.json()["paths"]
