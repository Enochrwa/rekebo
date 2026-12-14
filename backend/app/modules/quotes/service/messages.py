"""Small formatting helpers for messages (amounts shown to people)."""


def amount_text(amount: int) -> str:
    """35000 -> '35,000' (RWF has no minor unit; ADR-0010)."""
    return f"{amount:,}"
