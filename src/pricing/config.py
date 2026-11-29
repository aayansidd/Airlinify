"""Load the local pricing configuration."""

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, model_validator
from src.pricing.sim.scenarios import SCENARIO_LABELS, SimulationScenario

CONFIG_PATH = Path("config/config.yaml")


class Guardrails(BaseModel):
    """Relative price bounds and an optional absolute client minimum."""

    floor_multiplier: float = Field(gt=0, le=1)
    ceiling_multiplier: float = Field(ge=1, allow_inf_nan=False)
    min_price_pkr: int | None = Field(default=None, gt=0)


class Rules(BaseModel):
    """Configurable pricing position and flag thresholds."""

    over_price_index: float = Field(gt=1, allow_inf_nan=False)
    under_price_index: float = Field(gt=0, lt=1)
    target_price_index: float = Field(gt=0, allow_inf_nan=False)
    near_departure_days: int = Field(gt=0)
    near_departure_uplift: float = Field(ge=0, allow_inf_nan=False)


class Workflow(BaseModel):
    """Guarded bulk review settings for the analyst."""

    bulk_change_threshold_pct: float = Field(default=3.0, ge=0, le=100)


class RLSettings(BaseModel):
    """Reproducible tabular training and independent policy evaluation settings."""

    training_episodes: int = Field(default=12_000, gt=0)
    tuning_episodes: int = Field(default=1_000, gt=0)
    heldout_episodes: int = Field(default=1_000, ge=1_000)
    learning_rate: float = Field(default=0.10, gt=0, le=1)
    discount: float = Field(default=0.99, ge=0, le=1)
    initial_exploration: float = Field(default=1.0, ge=0, le=1)
    final_exploration: float = Field(default=0.05, ge=0, le=1)


class OpeningSpread(BaseModel):
    """Log-scale spreads for flight demand and daily shocks."""

    flight_spread: float = Field(ge=0, le=2)
    shock_spread: float = Field(ge=0, le=2)


class OpeningDemand(BaseModel):
    """Assumptions for bookings already made by the first observed quote."""

    booking_start_days: int = Field(default=42, ge=1, le=365)
    starting_shoppers_per_day: float = Field(default=5.4, gt=0)
    daily_arrival_growth: float = Field(default=.035, ge=0)
    purchase_intercept: float = Field(default=-.85, allow_inf_nan=False)
    price_sensitivity: float = Field(default=4, gt=0)
    weekend_uplift: float = Field(default=1.15, ge=1)
    peak_uplift: float = Field(default=1.25, ge=1)
    peak_dates: list[date] = Field(default_factory=list)
    shock_persistence: float = Field(default=.65, ge=0, lt=1)
    scenarios: dict[SimulationScenario, OpeningSpread] = Field(default_factory=lambda: {
        "baseline": OpeningSpread(flight_spread=.38, shock_spread=.22),
        "high_variation": OpeningSpread(flight_spread=.58, shock_spread=.40),
        "stress_test": OpeningSpread(flight_spread=.90, shock_spread=.68),
    })

    @model_validator(mode="after")
    def complete_scenarios(self) -> "OpeningDemand":
        """Require a profile for every selectable scenario."""
        if self.scenarios.keys() != SCENARIO_LABELS.keys():
            raise ValueError("Provide opening-demand settings for all three scenarios.")
        return self


class SeatFactorSettings(BaseModel):
    """Assumptions for the booking curve, demand response and seat-factor policy."""

    booking_curve: dict[int, float] = Field(default_factory=lambda: {0: .90, 3: .78, 7: .64, 14: .45, 21: .26, 30: .12, 40: 0})
    pace_threshold: float = Field(default=.08, gt=0, lt=1)
    close_days: float = Field(default=7, gt=0)
    late_days: float = Field(default=3, gt=0)
    high_factor: float = Field(default=.85, gt=0, le=1)
    low_factor: float = Field(default=.40, ge=0, lt=1)
    min_step: float = Field(default=.04, gt=0, lt=1)
    max_step: float = Field(default=.12, gt=0, lt=1)
    step_per_gap: float = Field(default=.35, gt=0)
    late_small_cut: float = Field(default=.02, gt=0, lt=1)
    close_raise_to_ceiling: float = Field(default=.35, gt=0, le=1)
    close_low_cut: float = Field(default=.12, gt=0, lt=1)
    purchase_intercept: float = Field(default=-.6, allow_inf_nan=False)
    price_sensitivity: float = Field(default=4, gt=0, allow_inf_nan=False)
    opening_demand: OpeningDemand = Field(default_factory=OpeningDemand)

    @model_validator(mode="after")
    def validate_curve(self) -> "SeatFactorSettings":
        """Require a bounded curve that fills as departure approaches and coherent thresholds."""
        points = sorted(self.booking_curve.items())
        if len(points) < 2 or points[0][0] != 0 or any(not 0 <= factor <= 1 for _, factor in points):
            raise ValueError("Booking curve needs a day-zero point and at least one earlier point, with factors in [0, 1].")
        if any(a < b for (_, a), (_, b) in zip(points, points[1:])):
            raise ValueError("Expected seat factor must increase or stay flat as departure approaches.")
        if self.low_factor >= self.high_factor or self.min_step > self.max_step or self.late_days > self.close_days:
            raise ValueError("Seat factor thresholds or price steps are out of order.")
        return self


class PricingConfig(BaseModel):
    """Settings for a single local client deployment."""

    client_airline: str = Field(min_length=1)
    domestic_airlines: list[str] = Field(min_length=1)
    price_guardrails: Guardrails
    recommender: Rules
    simulator: dict
    workflow: Workflow = Field(default_factory=Workflow)
    rl: RLSettings = Field(default_factory=RLSettings)
    seat_factor: SeatFactorSettings = Field(default_factory=SeatFactorSettings)
    use_load_in_fare_model: bool = False
    min_real_load_snapshots: int = Field(default=200, ge=1)

    @model_validator(mode="after")
    def validate_airlines(self) -> "PricingConfig":
        """Require the client to belong to the configured domestic market."""
        if self.client_airline not in self.domestic_airlines:
            raise ValueError("Add the client airline to domestic_airlines")
        return self


def load_config(path: Path = CONFIG_PATH) -> PricingConfig:
    """Read the YAML configuration from disk."""
    return PricingConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
