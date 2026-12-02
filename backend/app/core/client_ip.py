from starlette.requests import Request


def client_ip(request: Request, trusted_proxy_count: int) -> str | None:
    """Real client address behind `trusted_proxy_count` reverse proxies.

    `X-Forwarded-For` is only honoured when proxies are trusted, and only the entry appended by
    the OUTERMOST trusted proxy is used — everything to its left is attacker-controlled.
    """
    if trusted_proxy_count > 0:
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        index = len(parts) - trusted_proxy_count
        if 0 <= index < len(parts):
            return parts[index]
    return request.client.host if request.client else None
