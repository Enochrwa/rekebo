"""Pure rules for deposits (ADR-0036). The principle: either side may give money up (the customer
releases early, the shop refunds), but neither can take it alone against the other."""

from datetime import datetime, timedelta

MIN_DEPOSIT = 500
REQUEST_TTL = timedelta(days=7)
# Statuses in which a repair can still take a deposit.
REQUESTABLE = (
    "quote_approved",
    "received",
    "diagnosed",
    "parts_ordered",
    "repaired",
    "tested",
    "ready",
)
PARTS_REACHED = ("parts_ordered", "repaired", "tested", "ready", "collected")


def limit_for(milestone: str, *, total: int, committed: int, parts_percent: int) -> int:
    """The most that may be asked now. Deposits never add up to more than the approved quote."""
    room = max(total - committed, 0)
    if milestone == "parts":
        return min(room, total * parts_percent // 100)
    return room


def release_at(
    milestone: str, *, status: str, parts_evidence: bool, now: datetime, grace: timedelta
) -> datetime | None:
    """When held money becomes due to the shop, or None while the milestone is not reached.

    Collection releases everything. A parts deposit is also due a grace period after the shop
    both marked the parts ordered and showed a photo of them: the customer can object first."""
    if status == "collected":
        return now
    if milestone == "parts" and parts_evidence and status in PARTS_REACHED:
        return now + grace
    return None


def state_of(
    *,
    status: str,
    funded: int,
    released: int,
    refunded: int,
    open_kind: str | None,
    blocked: bool,
    stuck: str | None,
) -> str:
    """The single word screens show."""
    if open_kind == "collect":
        return "paying"
    if open_kind == "release":
        return "releasing"
    if open_kind == "refund":
        return "refunding"
    if stuck:
        return "stuck"
    if status == "held":
        return "disputed" if blocked else "held"
    if status == "closed":
        if released and refunded:
            return "split"
        return "released" if released else "refunded"
    return status  # requested, cancelled


def split(refund: int, held: list[int]) -> list[tuple[int, int]]:
    """Share a dispute settlement over several deposits, in order: (refund, release) for each."""
    if not 0 <= refund <= sum(held):
        raise ValueError("refund out of range")
    out: list[tuple[int, int]] = []
    for amount in held:
        back = min(refund, amount)
        refund -= back
        out.append((back, amount - back))
    return out
