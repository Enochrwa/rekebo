"""What needs attention in a district. Pure, so the thresholds are testable."""

# Stage 2 gates from the product requirements: most enquiries answered, median under two hours.
MIN_QUOTED_SHARE = 0.6
MAX_MEDIAN_MINUTES = 120
MIN_REQUESTS = 5  # fewer than this says nothing


def flags(
    *, stage: str | None, target: int, active: int, requests: int, quoted: int, median: int | None
) -> list[str]:
    out = []
    if stage in ("pilot", "live") and active < target:
        out.append("below_target")
    if requests and not active:
        out.append("demand_without_shops")
    elif requests >= MIN_REQUESTS and quoted / requests < MIN_QUOTED_SHARE:
        out.append("unanswered_requests")
    if requests >= MIN_REQUESTS and median is not None and median > MAX_MEDIAN_MINUTES:
        out.append("slow_quotes")
    return out
