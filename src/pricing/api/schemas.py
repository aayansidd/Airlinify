"""Validated analyst requests and advisory recommendation responses."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.pricing.data.features import canonical_fare_class


class RecommendationRequest(BaseModel):
    """Price one flight for the configured client airline."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    origin: str = Field(pattern=r"^[A-Z]{3}$")
    destination: str = Field(pattern=r"^[A-Z]{3}$")
    airline: str = Field(min_length=1, max_length=100)
    flight_code: str = Field(min_length=2, max_length=16, pattern=r"^[A-Z0-9-]+$")
    departure_dt: datetime
    fare_class: str
    current_price: float | None = Field(default=None, gt=0, allow_inf_nan=False)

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
    is_simulated: Literal[True]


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
