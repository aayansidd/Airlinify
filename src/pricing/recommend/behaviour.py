"""Exercise the real advisory rule on controlled inputs around one observed market."""

from dataclasses import replace

import pandas as pd

from src.pricing.config import PricingConfig
from src.pricing.recommend.service import seat_factor_advice
from src.pricing.sim.evaluate import eligible_quotes

DAYS = (3, 7, 14, 30)
FACTORS = (0, .20, .40, .60, .80, .95, 1)
POSITIONS = {"Below market": .90, "At market": 1.0, "Above market": 1.10}
READING = (
    "Behind pace and above market usually triggers a decrease. Ahead of pace and at or below market can support an increase. "
    "Very full flights close to departure move toward their ceiling, and very empty flights get a cut within their floor. "
    "The grid tests pricing logic with hypothetical inputs. Accuracy on real flights requires validation with actual bookings."
)


def behaviour_grid(fares: pd.DataFrame, model: dict, settings: PricingConfig) -> dict:
    """Cross days, hypothetical seat factor and price position using the active advisory logic."""
    candidates = [quote for quote in eligible_quotes(fares, model, settings) if quote.market["median"] is not None]
    if not candidates:
        raise ValueError(f"No {settings.client_airline} flight with a comparable market median is available.")
    quote = min(candidates, key=lambda item: (not (item.low <= round(item.market["median"] * .90)
                                                   <= round(item.market["median"] * 1.10) <= item.high), abs(item.days - 14)))
    median = quote.market["median"]
    cases = []
    for day in DAYS:
        for factor in FACTORS:
            for position, ratio in POSITIONS.items():
                # Keep the exact median for the at-market branch. The final quote still rounds to PKR.
                current = round(median * ratio) if ratio != 1 else median
                advice = seat_factor_advice(replace(quote, current=current), day, factor, settings)
                cases.append({"days_out": day, "seat_factor": factor, "is_simulated": True, "position": position,
                              "current_price": current, **advice})
    return {"client_airline": settings.client_airline, "flight_id": quote.identity, "route": quote.route, "market_median": median,
            "floor": quote.low, "ceiling": quote.high, "cases": cases, "reading": READING}


def compact_grid(result: dict) -> pd.DataFrame:
    """Put the three market positions side by side without hiding the change's direction."""
    rows = {}
    for case in result["cases"]:
        key = (case["days_out"], case["seat_factor"])
        row = rows.setdefault(key, {"Days out": key[0], "Input Simulated seat factor": f"{key[1]:.0%}"})
        row[case["position"]] = f"{case['action'].capitalize()} {case['change_pct']:+.1f}%"
    return pd.DataFrame(rows.values())
