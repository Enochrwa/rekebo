"""Quiet hours, evaluated in the pilot's local time (S4-06)."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

LOCAL = ZoneInfo("Africa/Kigali")


def is_quiet(now: datetime, start_min: int, end_min: int) -> bool:
    if start_min == end_min:
        return False
    local = now.astimezone(LOCAL)
    minute = local.hour * 60 + local.minute
    if start_min < end_min:
        return start_min <= minute < end_min
    return minute >= start_min or minute < end_min  # spans midnight


def quiet_ends_at(now: datetime, end_min: int) -> datetime:
    local = now.astimezone(LOCAL)
    end = local.replace(hour=end_min // 60, minute=end_min % 60, second=0, microsecond=0)
    if end <= local:
        end += timedelta(days=1)
    return end.astimezone(UTC)
