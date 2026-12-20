from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


class MetricsOut(BaseModel):
    requests_received: int
    quotes_sent: int
    median_first_quote_minutes: int | None
    jobs_approved: int
    customers: int
    value_rwf: int
    platform_jobs: int
    shop_owned_jobs: int
    platform_value_rwf: int
    jobs_collected: int
    collected_value_rwf: int
    reviews: int
    rating_average: float | None
    open_disputes: int


class WeekOut(BaseModel):
    id: UUID | None
    week_start: date
    week_end: date
    finished: bool
    metrics: MetricsOut
    notified: bool


class HistoryOut(BaseModel):
    current: WeekOut
    weeks: list[WeekOut]


class AttributedJobOut(BaseModel):
    ticket_id: UUID
    ticket_code: str
    approved_at: datetime
    status: str
    total_amount: int
    item: str
    attribution: Literal["platform", "shop_owned"]
    basis: str


class AttributionOut(BaseModel):
    since: date
    until: date
    platform_jobs: int
    shop_owned_jobs: int
    platform_value_rwf: int
    shop_owned_value_rwf: int
    jobs: list[AttributedJobOut]


class GateOut(BaseModel):
    weekly_active_shops: int
    quote_response_median_minutes: int | None
    devices_registered: int
    service_events: int
    targets: dict[str, int]
    met: dict[str, bool]
