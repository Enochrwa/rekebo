"""`ETag` / `If-Match` for mutable aggregates (api-design §1 'Concurrency', S5-06).

A missing header is `428 precondition.required` (the client must say which version it saw); a
stale one is `412 precondition.failed`. Weak validators are not accepted: these are strong tags.
"""

from app.core.errors import AppError


def etag(value: str) -> str:
    return f'"{value}"'


def require_match(if_match: str | None, current: str, *, allow_wildcard: bool = True) -> None:
    """`current` is the bare tag (no quotes)."""
    if not if_match or not if_match.strip():
        raise AppError(
            "precondition.required",
            status=428,
            title="Send the version you saw in If-Match",
            extra={"etag": etag(current)},
        )
    offered = {part.strip().removeprefix("W/").strip('"') for part in if_match.split(",")}
    if (allow_wildcard and "*" in offered) or current in offered:
        return
    raise AppError(
        "precondition.failed",
        status=412,
        title="This changed since you loaded it",
        extra={"etag": etag(current)},
    )
