"""Build public market comparisons and client-specific recommendations."""

from datetime import date, datetime
from math import ceil, floor

import pandas as pd

from src.pricing.config import PricingConfig
from src.pricing.data.features import flight_identity, pakistan_datetime
from src.pricing.models.fare_model import predict_expected_fare
from src.pricing.recommend.baselines import baseline_prices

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


def recommend_flight(
    fares: pd.DataFrame, model: dict, settings: PricingConfig, *,
    origin: str, destination: str, airline: str, flight_code: str,
    departure_dt: datetime, fare_class: str, current_price: float | None = None,
) -> dict:
    """Recommend a client-only price using dated public comparables and guardrails."""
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
    raw = round(candidates[DEFAULT_POLICY])
    bounds = settings.price_guardrails
    low = max(1, ceil(bounds.floor_multiplier * expected), bounds.min_price_pkr or 0)
    high = floor(bounds.ceiling_multiplier * expected)
    if low > high:
        raise ValueError(f"The configured minimum PKR {low:,} exceeds this flight's ceiling PKR {high:,}.")
    price = min(high, max(low, raw))
    explanation = [f"{days:.1f} days to departure as of the latest eligible scrape."]
    if market["median"] is None:
        explanation.append(f"Comparable rival fares are unavailable. The expected fare is PKR {expected:,.0f}.")
    else:
        explanation.extend([
            f"Lowest comparable rival fare is PKR {market['lowest']:,.0f} across {market['n_rivals']} rival airlines.",
            f"Client price is {price_index:.1%} of the comparable rival median of PKR {market['median']:,.0f}.",
        ])
    explanation.append(f"The market-index rule targets {settings.recommender.target_price_index:.0%} of its reference.")
    if price != raw:
        explanation.append(f"Guardrails moved the advisory price to PKR {price:,}.")
    return {
        "flight_id": identity,
        "current_price": current_price,
        "recommended_price": price,
        "action": "increase" if price > current_price else "decrease" if price < current_price else "hold",
        "change_pct": round(100 * (price / current_price - 1), 2),
        "policy_used": f"baseline:{DEFAULT_POLICY}",
        "baseline_recommendation": {"policy": DEFAULT_POLICY, "price": raw},
        "guardrails": {"floor": low, "ceiling": high, "applied": price != raw},
        "expected_revenue": {"current": None, "recommended": None, "is_simulated": True},
        "explanation": explanation,
        "competitor_snapshot": market,
        "price_index": price_index,
        "flag": price_flag(price_index, settings),
        "expected_fare_pkr": round(expected, 2),
        "as_of": as_of.isoformat(),
        "model_version": model["metadata"]["model_version"],
    }
