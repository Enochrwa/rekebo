"""Pure ticket rules: no database, no clock. Everything here is unit-tested in isolation."""

from datetime import datetime, timedelta

# status -> statuses a SHOP may move it to. `collected` is deliberately absent: only the customer
# (or the auto-close sweep after a recorded handover) can complete a ticket.
SHOP_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "quote_approved": ("received", "cancelled"),
    "received": ("diagnosed", "repaired", "cancelled"),
    "diagnosed": ("parts_ordered", "repaired", "cancelled"),
    "parts_ordered": ("repaired", "cancelled"),
    "repaired": ("tested", "cancelled"),
    "tested": ("ready", "repaired", "cancelled"),  # a failed test goes back to the bench
    "ready": ("cancelled",),
    "collected": (),
    "cancelled": (),
}
# The evidence stage that belongs to the status a ticket has just reached.
STAGE_OF_STATUS = {
    "received": "received",
    "diagnosed": "diagnosed",
    "parts_ordered": "parts",
    "repaired": "repaired",
    "tested": "tested",
    "ready": "handover",
}
# Statuses the customer is messaged about (every status is shown in the app).
MESSAGED_STATUSES = ("received", "parts_ordered", "ready", "cancelled")
HANDOVER_GRACE = timedelta(days=7)
REVIEW_WINDOW = timedelta(days=30)
MAX_PHOTOS_PER_STAGE = 8
MAX_PHOTOS_PER_TICKET = 30


def can_shop_move(current: str, target: str) -> bool:
    return target in SHOP_TRANSITIONS.get(current, ())


def next_steps(current: str) -> tuple[str, ...]:
    """What the shop UI offers as the next buttons."""
    return SHOP_TRANSITIONS.get(current, ())


def warranty_ends_at(
    collected_or_handed_over: datetime | None, warranty_days: int
) -> datetime | None:
    """The warranty starts when the customer has the device back."""
    if collected_or_handed_over is None or warranty_days <= 0:
        return None
    return collected_or_handed_over + timedelta(days=warranty_days)


def warranty_state(ends_at: datetime | None, warranty_days: int, now: datetime) -> str:
    """`none` (no warranty offered), `pending` (device not back yet), `active` or `expired`."""
    if warranty_days <= 0:
        return "none"
    if ends_at is None:
        return "pending"
    return "active" if ends_at > now else "expired"


def is_overdue(status: str, promised_ready_at: datetime, now: datetime) -> bool:
    """Promised time has passed and the device is still not ready."""
    return (
        status in ("quote_approved", "received", "diagnosed", "parts_ordered", "repaired", "tested")
        and promised_ready_at < now
    )


def auto_close_due(handed_over_at: datetime | None, now: datetime) -> bool:
    return handed_over_at is not None and handed_over_at + HANDOVER_GRACE <= now


def review_open(collected_at: datetime | None, basis: str | None, now: datetime) -> bool:
    """Reviews need the customer's own confirmation, within a window after collection."""
    return collected_at is not None and basis == "customer" and collected_at + REVIEW_WINDOW > now
