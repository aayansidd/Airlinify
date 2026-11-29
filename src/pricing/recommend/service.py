"""Build public market comparisons and client-specific recommendations."""

from dataclasses import dataclass
from datetime import date, datetime
from math import ceil, floor

import numpy as np
import pandas as pd

from src.pricing.config import PricingConfig
from src.pricing.data.features import flight_identity, pakistan_datetime
from src.pricing.models.fare_model import predict_expected_fare
from src.pricing.recommend.baselines import baseline_prices
from src.pricing.rl.qlearn import greedy_action
from src.pricing.sim.demand import SimulatorSettings, simulated_draws
from src.pricing.sim.env import PRICE_CHANGES, initial_state

DEFAULT_POLICY = "market_index"
MARKET_FIELDS = [
    "flight_id", "airline", "flight_code", "departure_dt",
    "fare_class", "price_pkr", "scrape_ts", "days_to_departure", "is_domestic_direct",
]


class NoMarketData(LookupError):
    """A route, date, or client fare has no matching public listing."""


def listed_route(fares: pd.DataFrame, origin: str, destination: str) -> pd.DataFrame:
    """Select positive listed fares for the route."""
    return fares.loc[fares["origin"].eq(origin) & fares["destination"].eq(destination) & fares["price_pkr"].gt(0)]


def latest_options(fares: pd.DataFrame) -> pd.DataFrame:
    """Keep the latest priced observation per flight and class, with ties at the lowest fare."""
    return fares.sort_values(["scrape_ts", "price_pkr"], ascending=[False, True]).drop_duplicates(
        ["flight_id", "fare_class"]
    ).sort_values(["departure_dt", "airline", "fare_class"])


def day_prices(fares: pd.DataFrame, origin: str, destination: str, departure_date: date) -> pd.DataFrame:
    """Return observed route fares for a departure date with a clear empty-data error."""
    route = listed_route(fares, origin, destination)
    day = route.loc[route["departure_dt"].dt.date.eq(departure_date)]
    if day.empty:
        raise NoMarketData(f"No listed fares for {origin} to {destination} on {departure_date}.")
    return day


def rival_snapshot(fares: pd.DataFrame, airline: str, fare_class: str) -> dict:
    """Summarize comparable public domestic listings from rival airlines."""
    rivals = fares.loc[
        fares["airline"].ne(airline) & fares["fare_class"].eq(fare_class) & fares["is_domestic_direct"]
    ]
    prices = rivals["price_pkr"]
    return {
        "lowest": float(prices.min()) if not prices.empty else None,
        "median": float(prices.median()) if not prices.empty else None,
        "mean": float(prices.mean()) if not prices.empty else None,
        "n_rivals": int(rivals["airline"].nunique()),
    }


def price_flag(index: float | None, settings: PricingConfig) -> str:
    """Classify price position using the client's thresholds."""
    if index is None:
        return "unbenchmarked"
    if index > settings.recommender.over_price_index:
        return "over"
    if index < settings.recommender.under_price_index:
        return "under"
    return "in_line"


def competitor_series(
    fares: pd.DataFrame, origin: str, destination: str, start: date, end: date, settings: PricingConfig,
) -> list[dict]:
    """Return per-date PIA position with indexes averaged across matched options."""
    route = listed_route(fares, origin, destination)
    dates = route["departure_dt"].dt.date
    selected = route.loc[dates.between(start, end)]
    if selected.empty:
        raise NoMarketData(f"No listed fares for {origin} to {destination} from {start} to {end}.")
    output = []
    for day, observations in selected.groupby(selected["departure_dt"].dt.date):
        latest = latest_options(observations)
        client = latest.loc[latest["airline"].eq(settings.client_airline)]
        snapshots = {
            tier: rival_snapshot(latest, settings.client_airline, tier)
            for tier in client["fare_class"].unique()
        }
        ratios = {"lowest": [], "median": [], "mean": []}
        references = {"lowest": [], "median": [], "mean": []}
        flagged = set()
        for row in client.itertuples():
            rival = snapshots[row.fare_class]
            if rival["median"] is None:
                continue
            for metric in ratios:
                ratios[metric].append(row.price_pkr / rival[metric])
                references[metric].append(rival[metric])
            if price_flag(row.price_pkr / rival["median"], settings) in ("over", "under"):
                flagged.add(row.flight_id)
        output.append({
            "date": day,
            "market_lowest_pkr": float(latest["price_pkr"].min()),
            "client_average_pkr": float(client["price_pkr"].mean()) if not client.empty else None,
            "client_flights": int(client["flight_id"].nunique()),
            "flagged_flights": len(flagged),
            "matched_client_fares": len(ratios["median"]),
            **{f"index_vs_{metric}": sum(values) / len(values) if values else None for metric, values in ratios.items()},
            **{f"rival_{metric}_pkr": sum(values) / len(values) if values else None for metric, values in references.items()},
        })
    return output


@dataclass(frozen=True)
class FareQuote:
    """The same snapshot inputs and price bounds used for all advisory policies."""

    identity: str
    route: str
    departure: datetime
    as_of: datetime
    days: float
    current: float
    expected: float
    low: int
    high: int
    market: dict
    price_index: float | None
    candidates: dict

    def price(self, policy: str) -> int:
        """Clip a policy's proposed fare to the client's PKR guardrails."""
        return self.clip_price(self.candidates[policy])

    def clip_price(self, proposed: float) -> int:
        """Round and cap a proposed price consistently for all policies."""
        return min(self.high, max(self.low, round(proposed)))


def prepare_quote(
    fares: pd.DataFrame, model: dict, settings: PricingConfig, *,
    origin: str, destination: str, airline: str, flight_code: str,
    departure_dt: datetime, fare_class: str, current_price: float | None = None,
) -> FareQuote:
    """Prepare client-only quote inputs from the latest eligible public snapshot."""
    if airline != settings.client_airline:
        raise PermissionError(f"Recommendations are available for {settings.client_airline}.")
    departure = pakistan_datetime(departure_dt)
    identity = flight_identity(departure, flight_code)
    day = day_prices(fares, origin, destination, departure.date())
    day = day.loc[day["scrape_ts"].le(departure)]
    if day.empty:
        raise NoMarketData("No route listings were available at or before this flight's departure.")
    latest = latest_options(day)
    client = latest.loc[
        latest["airline"].eq(airline) & latest["flight_id"].eq(identity) & latest["fare_class"].eq(fare_class)
    ]
    if current_price is None:
        if client.empty:
            raise NoMarketData("No current price for this flight and fare class. Supply current_price to price it.")
        current_price = float(client.iloc[0]["price_pkr"])
    as_of = day["scrape_ts"].max()
    days = (departure - as_of).total_seconds() / 86_400
    expected = predict_expected_fare({
        "airline": airline, "fare_class": fare_class, "departure_dt": departure,
        "days_to_departure": days,
    }, model)
    market = rival_snapshot(latest, airline, fare_class)
    price_index = current_price / market["median"] if market["median"] is not None else None
    candidates = baseline_prices(current_price, expected, days, market, settings.recommender)
    bounds = settings.price_guardrails
    low = max(1, ceil(bounds.floor_multiplier * expected), bounds.min_price_pkr or 0)
    high = floor(bounds.ceiling_multiplier * expected)
    if low > high:
        raise ValueError(f"The configured minimum PKR {low:,} exceeds this flight's ceiling PKR {high:,}.")
    return FareQuote(
        identity, f"{origin}-{destination}", departure, as_of, days, current_price,
        expected, low, high, market, price_index, candidates,
    )


def recommend_flight(
    fares: pd.DataFrame, model: dict, settings: PricingConfig, *, policy: str = DEFAULT_POLICY,
    fixed_multiplier: float = 1.0, q_table: np.ndarray | None = None, **flight,
) -> dict:
    """Serve a bounded advisory price and compare its hypothetical fixed-quote outcome."""
    quote = prepare_quote(fares, model, settings, **flight)
    sim = SimulatorSettings.model_validate(settings.simulator)
    capacity = sim.seats(settings.client_airline, quote.identity, quote.route)
    baseline = round(quote.current * fixed_multiplier) if policy == "fixed_multiplier" else round(quote.candidates[policy])
    raw, policy_used = baseline, f"baseline:{policy}"
    explanation = [f"{quote.days:.1f} days to departure as of the latest eligible scrape."]
    if quote.market["median"] is None:
        explanation.append(f"Comparable rival fares are unavailable. The expected fare is PKR {quote.expected:,.0f}.")
    else:
        explanation.extend([
            f"Lowest comparable rival fare is PKR {quote.market['lowest']:,.0f} across {quote.market['n_rivals']} rival airlines.",
            f"Client price is {quote.price_index:.1%} of the comparable rival median of PKR {quote.market['median']:,.0f}.",
        ])
    reasons = {
        "keep_current": "The selected rule keeps the current price within the guardrails.",
        "match_lowest": "The lowest-fare rule aims to match the lowest comparable public rival fare.",
        "market_index": f"The market-index rule targets {settings.recommender.target_price_index:.0%} of its reference.",
        "time_based": "The time-based rule raises the reference fare within the configured window near departure.",
        "fixed_multiplier": f"The fixed rule quotes {fixed_multiplier:.2f}× the current listed fare before applying guardrails.",
    }
    if q_table is not None and quote.days > 0:
        action = greedy_action(q_table, initial_state(quote, capacity))
        change = PRICE_CHANGES[action]
        raw, policy_used = round(quote.current * (1 + change)), "rl:q_learning"
        explanation.append(f"The Simulated Q-learning policy selected a {change:+.0%} first price step under the configured capacity assumption.")
    else:
        explanation.append(reasons[policy])
    price = quote.clip_price(raw)
    if price != raw:
        explanation.append(f"Guardrails moved the advisory price to PKR {price:,}.")
    draws = simulated_draws(
        departure=quote.departure, days_to_departure=quote.days, expected_fare=quote.expected,
        capacity=capacity, rivals=quote.market["n_rivals"],
        scenarios=sim.comparison_scenarios, settings=sim, seed=sim.seed,
    )
    current = quote.current
    current_seats = float(draws.bookings(current, sim.price_sensitivity).mean())
    advised_seats = float(draws.bookings(price, sim.price_sensitivity).mean())
    return {
        "flight_id": quote.identity,
        "current_price": current,
        "recommended_price": price,
        "action": "increase" if price > current else "decrease" if price < current else "hold",
        "change_pct": round(100 * (price / current - 1), 2),
        "policy_used": policy_used,
        "baseline_recommendation": {"policy": policy, "price": baseline},
        "guardrails": {"floor": quote.low, "ceiling": quote.high, "applied": price != raw},
        "expected_revenue": {
            "current": round(current_seats * current, 2),
            "recommended": round(advised_seats * price, 2),
            "is_simulated": True,
        },
        "simulated_bookings": {
            "current": current_seats, "recommended": advised_seats, "capacity": capacity,
            "scenarios": sim.comparison_scenarios, "booking_window_days": quote.days, "is_simulated": True,
        },
        "explanation": explanation,
        "competitor_snapshot": quote.market,
        "price_index": quote.price_index,
        "flag": price_flag(quote.price_index, settings),
        "expected_fare_pkr": round(quote.expected, 2),
        "as_of": quote.as_of.isoformat(),
        "model_version": model["metadata"]["model_version"],
    }
