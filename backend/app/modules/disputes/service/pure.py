"""Dispute rules that need no database."""

from datetime import datetime, timedelta

from app.modules.disputes.models import CUSTOMER_REASONS, SHOP_REASONS

RESPONSE_DAYS = 3  # the other side's time to answer before the case goes to a mediator
TARGET_DAYS = 7  # the platform's target: a decision within a week of opening
STALE_PROPOSAL_DAYS = 14  # a proposal nobody answers closes the case
OPEN_WINDOW_DAYS = 30  # a collected repair can be disputed for at least this long
MAX_MESSAGES_PER_SIDE = 30

REPAIR_IN_PROGRESS = ("received", "diagnosed", "parts_ordered", "repaired", "tested", "ready")


def deadlines(now: datetime) -> tuple[datetime, datetime]:
    return now + timedelta(days=RESPONSE_DAYS), now + timedelta(days=TARGET_DAYS)


def allowed_reasons(side: str) -> tuple[str, ...]:
    return CUSTOMER_REASONS if side == "customer" else SHOP_REASONS


def eligibility(
    side: str,
    *,
    status: str,
    collected_at: datetime | None,
    warranty_days: int,
    now: datetime,
) -> str | None:
    """None when the side may open a dispute about a ticket in this state, else an error code."""
    if status == "collected" and collected_at is not None:
        window = max(OPEN_WINDOW_DAYS, warranty_days if side == "customer" else 0)
        return None if now <= collected_at + timedelta(days=window) else "dispute.window_closed"
    if side == "customer" and status in REPAIR_IN_PROGRESS:
        return None
    if side == "shop" and status == "ready":
        return None
    return "dispute.not_eligible"


def other_side(side: str) -> str:
    return "shop" if side == "customer" else "customer"


def overdue(due_at: datetime, status: str, now: datetime) -> bool:
    return status in ("open", "in_mediation", "proposed") and due_at < now
