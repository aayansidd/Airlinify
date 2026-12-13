"""Validated analyst requests and advisory recommendation responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.pricing.data.features import canonical_fare_class
from src.pricing.sim.scenarios import DEFAULT_SCENARIO, SimulationScenario


class LoadInput(BaseModel):
    """A real analyst-provided reading, expressed as a count or a fraction."""

    seats_sold: int | None = Field(default=None, ge=0)
    capacity: int | None = Field(default=None, gt=0)
    seat_factor: float | None = Field(default=None, ge=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def consistent_load(self):
        """Validate the denominator and the mutually exclusive input formats."""
        if self.seats_sold is not None:
            if self.capacity is None or self.seats_sold > self.capacity or self.seat_factor is not None:
                raise ValueError("Enter seats sold with capacity, or enter seat factor instead.")
        elif self.seat_factor is None and self.capacity is not None:
            raise ValueError("Capacity must accompany seats sold or seat factor.")
        return self


class RecommendationRequest(LoadInput):
    """Price one flight for the configured client airline."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    origin: str = Field(pattern=r"^[A-Z]{3}$")
    destination: str = Field(pattern=r"^[A-Z]{3}$")
    airline: str = Field(min_length=1, max_length=100)
    flight_code: str = Field(min_length=2, max_length=16, pattern=r"^[A-Z0-9-]+$")
    departure_dt: datetime
    fare_class: str
    current_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    simulation_scenario: SimulationScenario = DEFAULT_SCENARIO

    @field_validator("origin", "destination", "flight_code", mode="before")
    @classmethod
    def normalize_codes(cls, value):
        """Canonicalize airport and flight codes before validation."""
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("fare_class")
    @classmethod
    def normalize_fare_class(cls, value: str) -> str:
        """Require a comparable baggage allowance."""
        tier = canonical_fare_class(value)
        if tier == "unknown":
            raise ValueError("Use nil or a baggage allowance in kilograms")
        return tier


class ManualLoadRequest(LoadInput):
    """Append an analyst's load reading to the client flight's history."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    flight_id: str = Field(min_length=1, max_length=64)
    origin: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    destination: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    analyst: str = Field(min_length=1, max_length=100)
    note: str | None = Field(default=None, max_length=500)
    as_of_ts: datetime | None = None

    @model_validator(mode="after")
    def require_load(self):
        """Require a reading and allow route disambiguation when needed."""
        if self.seats_sold is None and self.seat_factor is None:
            raise ValueError("Enter seats sold or seat factor.")
        if (self.origin is None) != (self.destination is None):
            raise ValueError("Provide both origin and destination to specify a route.")
        return self


class BaselineRecommendation(BaseModel):
    """Price suggested by the selected explainable rule."""

    policy: str
    price: int


class PriceBounds(BaseModel):
    """Price bounds applied to the advisory price."""

    floor: int
    ceiling: int
    applied: bool


class SimulatedRevenue(BaseModel):
    """Simulated revenue for holding the current and recommended fare to departure."""

    current: float | None
    recommended: float | None
    is_simulated: Literal[True]


class CompetitorSnapshot(BaseModel):
    """Comparable public fares for the same departure day."""

    lowest: float | None
    median: float | None
    mean: float | None
    n_rivals: int


class SimulatedBookings(BaseModel):
    """Hypothetical mean seats and comparison setup for the two fixed quotes."""

    current: float
    recommended: float
    capacity: int
    scenarios: int
    booking_window_days: float
    opening_seats: int
    current_departure_seat_factor: float
    recommended_departure_seat_factor: float
    simulation_scenario: SimulationScenario
    simulation_scenario_label: str
    is_simulated: Literal[True]


class SeatFactor(BaseModel):
    """A current flight-wide reading and its comparison with the assumed curve."""

    value: float | None
    seats_sold: int | None
    seats_remaining: int | None
    capacity: int | None
    source: Literal["dcs", "manual", "scraper", "simulated"]
    source_label: str
    is_simulated: bool
    simulation_scenario: SimulationScenario | None = None
    simulation_scenario_label: str | None = None
    expected_at_this_point: float
    pace: Literal["ahead", "on_pace", "behind"] | None
    as_of_ts: datetime
    capacity_source: str
    seats_sold_is_estimated: bool
    scraper_seats_left: int | None


class RecommendationResponse(BaseModel):
    """Return a guardrailed advisory price and enough evidence to explain it."""

    recommendation_id: str
    flight_id: str
    current_price: float
    recommended_price: int
    action: Literal["increase", "decrease", "hold"]
    change_pct: float
    policy_used: str
    baseline_recommendation: BaselineRecommendation
    guardrails: PriceBounds
    expected_revenue: SimulatedRevenue
    simulated_bookings: SimulatedBookings
    seat_factor: SeatFactor
    seat_factor_alternative: BaselineRecommendation
    seat_factor_explanation: str
    explanation: list[str]
    competitor_snapshot: CompetitorSnapshot
    price_index: float | None
    flag: Literal["over", "under", "in_line", "unbenchmarked"]
    expected_fare_pkr: float
    as_of: datetime
    model_version: str


class DecisionRequest(BaseModel):
    """Capture an analyst's explicit action on a stored recommendation."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    recommendation_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    analyst: str = Field(min_length=1, max_length=100)
    decision: Literal["accepted", "edited", "rejected", "pending"]
    final_price: int | None = Field(default=None, gt=0)
    note: str | None = Field(default=None, max_length=500)
    reason: str | None = Field(default=None, max_length=100)


class BulkDecisionRequest(BaseModel):
    """A confirmed batch of recommendation IDs to apply."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    recommendation_ids: list[str] = Field(min_length=1, max_length=1000)
    analyst: str = Field(min_length=1, max_length=100)
    confirmed: Literal[True]
    # "eligible" keeps the configured change threshold; "all_pending" accepts every pending guardrailed price.
    scope: Literal["eligible", "all_pending"] = "eligible"
