"""Seeded simulations of bookings from a fare snapshot to departure."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Annotated, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

Capacity = Annotated[int, Field(gt=0)]


class SimulatorSettings(BaseModel):
    """Validated hypothetical inputs for a local simulation."""

    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")

    capacity: Capacity = 150
    capacity_by_airline: dict[str, Capacity] = Field(default_factory=dict)
    capacity_by_flight: dict[str, Capacity] = Field(default_factory=dict)
    daily_arrival_rate: float = Field(default=8.0, ge=0)
    urgency: float = Field(default=0.05, ge=0)
    weekend_arrival_multiplier: float = Field(default=1.15, gt=0)
    price_sensitivity: float = Field(default=3.0, gt=0)
    leisure_sensitivity_multiplier: float = Field(default=1.25, gt=0)
    competitor_behavior: Literal["model_fare_plus_seeded_noise"] = "model_fare_plus_seeded_noise"
    competitor_noise_std: float = Field(default=0.05, ge=0)
    seed: int = Field(default=42, ge=0)
    purchase_intercept: float = 0.0
    evaluation_scenarios: int = Field(default=1000, ge=1000)
    comparison_scenarios: int = Field(default=256, gt=0)
    sensitivity_change: float = Field(default=0.30, gt=0, lt=1)
    fallback_rival_count: int = Field(default=1, gt=0)

    def seats(self, airline: str, flight_id: str, route: str) -> int:
        """Resolve a simulated capacity by route-qualified flight, flight, or airline."""
        return self.capacity_override(airline, flight_id, route) or self.capacity

    def capacity_override(self, airline: str, flight_id: str, route: str) -> int | None:
        """Return an explicitly configured capacity when one exists."""
        return self.capacity_by_flight.get(
            f"{route}/{flight_id}",
            self.capacity_by_flight.get(flight_id, self.capacity_by_airline.get(airline)),
        )


@dataclass(frozen=True)
class BookingDraws:
    """Shared random draws so all quotes face the same simulated market."""

    capacity: int
    reference: np.ndarray
    lowest: np.ndarray
    purchase_uniforms: np.ndarray
    arrivals_mask: np.ndarray
    urgency: np.ndarray
    sensitivity_factor: float

    def bookings(self, price: float, sensitivity: float, seats_remaining: int | None = None) -> np.ndarray:
        """Return simulated seats sold per episode, capped by remaining inventory."""
        logits = self.urgency - sensitivity * self.sensitivity_factor * (price / self.reference - 1)
        probability = 1 / (1 + np.exp(-np.clip(logits, -700, 700)))
        purchases = self.arrivals_mask & (self.purchase_uniforms < probability[..., None])
        return np.minimum(self.capacity if seats_remaining is None else seats_remaining, purchases.sum(axis=(1, 2)))


def simulated_draws(
    *, departure: datetime, days_to_departure: float, expected_fare: float, capacity: int,
    rivals: int, scenarios: int, settings: SimulatorSettings, seed: int | np.random.SeedSequence,
) -> BookingDraws:
    """Draw Poisson arrivals and rival prices for the actual remaining booking horizon."""
    rng = np.random.default_rng(seed)
    left = np.arange(float(days_to_departure), 0, -1)
    elapsed = days_to_departure - left
    weekend = np.array([(departure - timedelta(days=float(days))).weekday() >= 5 for days in left])
    rates = settings.daily_arrival_rate * (1 + settings.urgency * elapsed) * np.minimum(1, left)
    rates *= np.where(weekend, settings.weekend_arrival_multiplier, 1)
    arrivals = rng.poisson(rates, size=(scenarios, len(left)))
    rival_count = max(rivals, settings.fallback_rival_count)
    noise = rng.normal(0, settings.competitor_noise_std, size=(scenarios, len(left), rival_count))
    rival_prices = np.maximum(1, expected_fare * (1 + noise))
    reference = np.median(rival_prices, axis=2)
    width = int(arrivals.max(initial=0))
    uniforms = rng.random((scenarios, len(left), width))
    return BookingDraws(
        capacity, reference, rival_prices.min(axis=2), uniforms, np.arange(width) < arrivals[..., None],
        settings.purchase_intercept + settings.urgency * elapsed,
        settings.leisure_sensitivity_multiplier if departure.weekday() >= 5 else 1.0,
    )
