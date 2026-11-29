"""Replay assumed bookings before the first quote independently of the pace benchmark."""

from datetime import timedelta
from hashlib import sha256
from math import exp, sqrt

import numpy as np

from src.pricing.config import OpeningDemand
from src.pricing.sim.scenarios import SimulationScenario

OPENING_VERSION = "varied-v1"


def opening_version(demand: OpeningDemand, seed: int, capacity: int) -> str:
    """Identify the assumptions behind a stored estimate without using the booking benchmark."""
    payload = f"{OPENING_VERSION}/{seed}/{capacity}/{demand.model_dump_json()}"
    return sha256(payload.encode()).hexdigest()


def opening_bookings(quote, capacity: int, demand: OpeningDemand, seed: int, scenario: SimulationScenario) -> int:
    """Simulate price-sensitive bookings with one persistent flight effect and daily shocks."""
    start = demand.booking_start_days
    elapsed = max(0.0, start - quote.days)
    if elapsed == 0:
        return 0

    key = int.from_bytes(sha256(f"{quote.route}/{quote.identity}".encode()).digest()[:8], "big")
    rng = np.random.default_rng([seed, key])
    spread = demand.scenarios[scenario]
    # Center lognormal multipliers at mean one so wider scenarios widen demand rather than raising its mean.
    flight_level = exp(spread.flight_spread * rng.normal() - .5 * spread.flight_spread**2)
    shocks = rng.normal(size=start)
    persistence = demand.shock_persistence
    for day in range(1, start):
        shocks[day] = persistence * shocks[day - 1] + sqrt(1 - persistence**2) * shocks[day]

    calendar = [(quote.departure - timedelta(days=start - day)).date() for day in range(start)]
    effective_dates = set(demand.peak_dates)
    peak_departure = quote.departure.date() in effective_dates
    rates = (demand.starting_shoppers_per_day * (1 + demand.daily_arrival_growth * np.arange(start)) * flight_level
             * np.exp(spread.shock_spread * shocks - .5 * spread.shock_spread**2))
    rates *= np.array([(demand.weekend_uplift if day.weekday() >= 5 else 1)
                       * (demand.peak_uplift if peak_departure or day in effective_dates else 1) for day in calendar])
    arrivals = rng.poisson(rates)
    # Share the same shoppers and arrival times across price counterfactuals and lead times.
    day_index = np.repeat(np.arange(start), arrivals)
    arrived = day_index + rng.random(len(day_index)) < elapsed
    reference = quote.market["median"] or quote.expected
    logit = np.clip(demand.purchase_intercept - demand.price_sensitivity * (quote.current / reference - 1), -700, 700)
    chance = 1 / (1 + exp(-logit))
    return min(capacity, int(np.count_nonzero(arrived & (rng.random(len(day_index)) < chance))))
