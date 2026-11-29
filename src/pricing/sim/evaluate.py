"""Evaluate the four advisory pricing rules on shared simulated PIA scenarios."""

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from src.pricing.config import PricingConfig, load_config
from src.pricing.audit.log import AUDIT_PATH
from src.pricing.data.clean import LONG_PATH, _write_text, data_summary, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.models.load_features import REAL_FEATURE, attach_real_loads
from src.pricing.recommend.service import FareQuote, latest_options, prepare_quote
from src.pricing.sim.demand import SimulatorSettings, simulated_draws

POLICIES = ("keep_current", "match_lowest", "market_index", "time_based")
POLICY_PATH = Path("models/v2/sim_policy.json")
REPORT_PATH = Path("reports/sim_results.md")


def settings_hash(settings: PricingConfig) -> str:
    """Fingerprint just the settings that change the simulated policy ranking."""
    values = settings.model_dump(include={"client_airline", "price_guardrails", "recommender", "simulator"})
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def active_evaluation(path: Path, settings: PricingConfig, model: dict, data_hash: str) -> dict | None:
    """Return a policy comparison when its model, data and configuration still match."""
    try:
        result = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (
        result.get("winner") in POLICIES and result.get("settings_hash") == settings_hash(settings)
        and result.get("model_version") == model["metadata"]["model_version"] and result.get("data_hash") == data_hash
    ):
        return result
    return None


def _report(result: dict) -> str:
    lines = [
        "# PIA simulated pricing policy comparison", "",
        f"{result['scenarios']:,} seeded **simulated** episodes sampled from {result['flight_count']} eligible PIA flights. "
        "Each flight contributes one baggage class, preferring no checked baggage. "
        "Each policy quotes once within the guardrails at the latest eligible public snapshot and holds that price through departure. "
        "The same random draws are shared across policies and sensitivity settings.",
        "",
        f"The served policy is **{result['winner']}** under the configured simulated demand assumptions.",
        "",
    ]
    for variant in result["variants"]:
        lines += [
            f"## {variant['label']}", "",
            "| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |",
            "| --- | ---: | ---: | ---: |",
            *(
                f"| {row['policy']} | {row['mean_revenue']:,.2f} | {row['std_revenue']:,.2f} | {row['mean_load_factor']:.1%} |"
                for row in variant["policies"]
            ),
            "", f"Highest simulated mean revenue: **{variant['winner']}**.", "",
        ]
    winners = {variant["winner"] for variant in result["variants"]}
    lines += [
        "**Sensitivity outcome.** " + ("The best policy changes." if len(winners) > 1 else "The best policy stays the same."),
        "",
        "## Simulated assumptions", "",
        "Poisson arrivals rise linearly with elapsed booking-window days and receive a weekend multiplier. "
        "Purchases use a logistic probability based on quote divided by the simulated rival median, with elapsed-day urgency. "
        "Weekend departures have higher price sensitivity. Rival fares equal the model's expected fare plus seeded proportional Gaussian noise. "
        "Simulated bookings stop at capacity. Observed fares and the comparison benchmark remain public listings.",
        "",
        *(
            f"- `{key}` = `{value}`. ASSUMPTION: no data behind this; calibrate with DCS loads if available."
            for key, value in result["assumptions"].items()
        ),
        "",
        "Simulated revenue and load factors are hypothetical. The workbook provides no real bookings, loads, or revenue.",
        "",
    ]
    return "\n".join(lines)


def eligible_quotes(data: pd.DataFrame, model: dict, settings: PricingConfig) -> list[FareQuote]:
    """Use one priced domestic option per route and flight, preferring no checked baggage."""
    if settings.use_load_in_fare_model and REAL_FEATURE in model["metadata"].get("features", []):
        data = attach_real_loads(data, settings, AUDIT_PATH)
    own = data.loc[
        data["airline"].eq(settings.client_airline) & data["is_domestic_direct"]
        & data["price_pkr"].gt(0) & data["fare_class"].ne("unknown")
    ]
    per_route = [latest_options(group) for _, group in own.groupby(["origin", "destination"])]
    if not per_route:
        raise ValueError(f"No priced observations for {settings.client_airline}.")
    flights = pd.concat(per_route).assign(preferred=lambda frame: frame["fare_class"].eq("nil")).sort_values(
        ["origin", "destination", "flight_id", "preferred", "fare_class"], ascending=[True, True, True, False, True],
    ).drop_duplicates(["origin", "destination", "flight_id"])
    return [
        prepare_quote(
            data, model, settings, origin=row.origin, destination=row.destination, airline=row.airline,
            flight_code=row.flight_code, departure_dt=row.departure_dt, fare_class=row.fare_class,
            real_seat_factor=getattr(row, REAL_FEATURE, None),
        ) for row in flights.itertuples()
    ]


def sensitivity_variants(sim: SimulatorSettings) -> tuple[tuple[str, float], ...]:
    """Return configured, lower and higher price-sensitivity settings."""
    change = sim.sensitivity_change
    return ("Configured sensitivity", 1.0), (f"Sensitivity -{change:.0%}", 1 - change), (f"Sensitivity +{change:.0%}", 1 + change)


def evaluate_simulator() -> dict:
    """Compare rule-based quotes, run the sensitivity check, and publish a policy artifact."""
    settings = load_config()
    sim = SimulatorSettings.model_validate(settings.simulator)
    data = read_fares()
    model = joblib.load(MODEL_PATH)
    quotes = eligible_quotes(data, model, settings)
    rng = np.random.default_rng(sim.seed)
    frequencies = np.bincount(rng.integers(len(quotes), size=sim.evaluation_scenarios), minlength=len(quotes))
    shifts = sensitivity_variants(sim)
    values = [{policy: [] for policy in POLICIES} for _ in shifts]
    factors = [{policy: [] for policy in POLICIES} for _ in shifts]
    for index, (quote, count) in enumerate(zip(quotes, frequencies, strict=True)):
        if not count:
            continue
        capacity = sim.seats(settings.client_airline, quote.identity, quote.route)
        draws = simulated_draws(
            departure=quote.departure, days_to_departure=quote.days, expected_fare=quote.expected,
            capacity=capacity, rivals=quote.market["n_rivals"], scenarios=int(count), settings=sim,
            seed=np.random.SeedSequence([sim.seed, index]),
        )
        for variant, (_, multiplier) in enumerate(shifts):
            for policy in POLICIES:
                price = quote.price(policy)
                booked = draws.bookings(price, sim.price_sensitivity * multiplier)
                values[variant][policy].extend(booked * price)
                factors[variant][policy].extend(booked / capacity)
    variants = []
    for index, (label, multiplier) in enumerate(shifts):
        policies = [{
            "policy": policy, "mean_revenue": float(np.mean(values[index][policy])),
            "std_revenue": float(np.std(values[index][policy])),
            "mean_load_factor": float(np.mean(factors[index][policy])),
        } for policy in POLICIES]
        variants.append({"label": label, "sensitivity": sim.price_sensitivity * multiplier, "policies": policies,
                         "winner": max(policies, key=lambda row: row["mean_revenue"])["policy"]})
    result = {
        "client_airline": settings.client_airline, "is_simulated": True, "winner": variants[0]["winner"],
        "scenarios": sim.evaluation_scenarios, "flight_count": len(quotes), "variants": variants,
        "settings_hash": settings_hash(settings), "model_version": model["metadata"]["model_version"],
        "data_hash": data_summary(data, LONG_PATH)["data_hash"], "assumptions": sim.model_dump(),
    }
    _write_text(REPORT_PATH, _report(result))
    _write_text(POLICY_PATH, json.dumps(result, indent=2))
    return result
