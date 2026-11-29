"""Recommend fares by maximizing revenue under simulated demand."""

from datetime import datetime
from math import ceil, exp, floor, log
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.predict import PredictionInputError, PredictionResponse

MIN_PRICE_RATIO = 0.50
MAX_PRICE_RATIO = 1.50
MAX_SIMULATED_SEATS = 500
MAX_ELASTICITY = 5.0
MAX_LEAD_TIME_DECAY = 0.10


class SimulatedDemandAssumptions(BaseModel):
    """Adjustable inputs for the simulated demand curve."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    base_demand: float = Field(
        default=160.0, ge=0, le=MAX_SIMULATED_SEATS,
        description="Simulated expected bookings at the market reference price with zero days remaining, before capacity",
    )
    elasticity: float = Field(
        default=1.5, ge=0, le=MAX_ELASTICITY,
        description="Magnitude of the simulated proportional demand response to price",
    )
    capacity: int = Field(
        default=120, ge=0, le=MAX_SIMULATED_SEATS,
        description="Maximum bookings in the simulation",
    )
    lead_time_decay: float = Field(
        default=0.02, ge=-MAX_LEAD_TIME_DECAY, le=MAX_LEAD_TIME_DECAY,
        description="Per-day decay of simulated demand as lead time increases. Negative values reverse the effect.",
    )


class SimulatedRecommendation(BaseModel):
    """Price and revenue comparison for one simulated scenario."""

    simulated: Literal[True] = True
    market_reference_pkr: int
    recommended_price_pkr: int
    simulated_expected_bookings: float
    simulated_expected_revenue_pkr: float
    simulated_reference_revenue_pkr: float
    min_price_pkr: int
    max_price_pkr: int
    snapshot_datetime: datetime


def simulate_demand(
    price_pkr: int,
    market_reference_pkr: int,
    days_to_departure: float,
    assumptions: SimulatedDemandAssumptions,
) -> float:
    """Return simulated expected bookings in one opportunity, capped at capacity.

    The uncapped curve is base_demand * (price / reference) ** -elasticity
    * exp(-lead_time_decay * days_to_departure).

    Replace this function with a demand estimate derived from real DCS load data
    when it is available. The price search only relies on the returned bookings.
    """
    if assumptions.base_demand == 0 or assumptions.capacity == 0:
        return 0.0
    # Compute the constant-elasticity curve in log space so the capacity cap
    # also works for very large positive lead-time adjustments.
    log_demand = (
        log(assumptions.base_demand)
        - assumptions.elasticity * log(price_pkr / market_reference_pkr)
        - assumptions.lead_time_decay * days_to_departure
    )
    if log_demand >= log(assumptions.capacity):
        return float(assumptions.capacity)
    return exp(log_demand)


def recommend_price(
    estimate: PredictionResponse,
    departure: datetime,
    assumptions: SimulatedDemandAssumptions,
) -> SimulatedRecommendation:
    """Find the whole-PKR fare with the highest simulated expected revenue."""
    reference = estimate.predicted_fare_pkr
    if reference < 1:
        raise PredictionInputError("The simulation needs a positive market reference fare.")
    days_to_departure = (departure - estimate.snapshot_datetime).total_seconds() / 86_400
    if days_to_departure < 0:
        raise PredictionInputError("Snapshot must be at or before departure.")

    minimum = ceil(reference * MIN_PRICE_RATIO)
    maximum = floor(reference * MAX_PRICE_RATIO)

    def rank(price: int) -> tuple[float, int, int]:
        bookings = simulate_demand(price, reference, days_to_departure, assumptions)
        revenue = round(price * bookings, 2)
        return revenue, -abs(price - reference), -price

    price = max(range(minimum, maximum + 1), key=rank)
    bookings = simulate_demand(price, reference, days_to_departure, assumptions)
    reference_bookings = simulate_demand(reference, reference, days_to_departure, assumptions)
    return SimulatedRecommendation(
        market_reference_pkr=reference,
        recommended_price_pkr=price,
        simulated_expected_bookings=round(bookings, 2),
        simulated_expected_revenue_pkr=round(price * bookings, 2),
        simulated_reference_revenue_pkr=round(reference * reference_bookings, 2),
        min_price_pkr=minimum,
        max_price_pkr=maximum,
        snapshot_datetime=estimate.snapshot_datetime,
    )
