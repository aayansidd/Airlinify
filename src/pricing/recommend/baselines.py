"""Explainable advisory pricing policies."""

from src.pricing.config import Rules


def baseline_prices(current: float, expected: float, days: float, market: dict, rules: Rules) -> dict[str, float]:
    """Return the unconstrained prices from the four rule-based policies."""
    reference = market["median"] if market["median"] is not None else expected
    lowest = market["lowest"] if market["lowest"] is not None else expected
    urgency = max(0.0, 1 - days / rules.near_departure_days)
    return {
        "keep_current": current,
        "match_lowest": lowest,
        "market_index": reference * rules.target_price_index,
        "time_based": reference * (1 + urgency * rules.near_departure_uplift),
    }
