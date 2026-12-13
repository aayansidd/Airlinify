"""Flight-wide seat factor, booking pace and bounded pricing rules."""

from collections.abc import Iterable
from dataclasses import replace

import numpy as np

from src.pricing.config import PricingConfig, SeatFactorSettings
from src.pricing.data.loads import LoadObservation, REAL_SOURCES, SOURCE_LABELS
from src.pricing.sim.demand import SimulatorSettings
from src.pricing.sim.opening_demand import opening_bookings
from src.pricing.sim.scenarios import DEFAULT_SCENARIO, SCENARIO_LABELS, SimulationScenario


def demand_profile(config: PricingConfig) -> SimulatorSettings:
    """Use the Phase 6.5 demand assumptions while retaining the Phase 6 profile."""
    return SimulatorSettings.model_validate({**config.simulator,
        "price_sensitivity": config.seat_factor.price_sensitivity, "purchase_intercept": config.seat_factor.purchase_intercept})


def expected_factor(days: float, settings: SeatFactorSettings) -> float:
    """Interpolate the configured booking curve at fractional lead time."""
    days_axis, expected = zip(*sorted(settings.booking_curve.items()))
    return float(np.interp(days, days_axis, expected))


def pace_class(gap: float, threshold: float) -> str:
    """Label bookings versus expected as ahead, on pace, or behind."""
    return "ahead" if gap > threshold else "behind" if gap < -threshold else "on_pace"


def complete_load(reading: LoadObservation, fallback_capacity: int) -> LoadObservation:
    """Resolve partial readings against known or explicitly assumed capacity."""
    capacity = reading.capacity or fallback_capacity
    sold = reading.seats_sold
    factor = reading.seat_factor
    if factor is None and sold is not None and sold <= capacity:
        factor = sold / capacity
    if sold is None and factor is not None:
        sold = round(factor * capacity)
    if sold is not None and sold > capacity:
        return reading
    return replace(reading, seats_sold=sold, capacity=capacity, seat_factor=factor)


def select_real(readings: Iterable[LoadObservation], capacity: int) -> LoadObservation | None:
    """Take the latest usable real observation, preferring Manual on timestamp ties."""
    ordered = sorted(readings, key=lambda x: (x.load_asof_ts, x.load_source == "manual"), reverse=True)
    for reading in ordered:
        if reading.load_source in REAL_SOURCES and complete_load(reading, capacity).seat_factor is not None:
            return reading
    return None


def simulated_opening(quote, capacity: int, config: PricingConfig, sim: SimulatorSettings,
                      scenario: SimulationScenario = DEFAULT_SCENARIO) -> LoadObservation:
    """Replay price-sensitive bookings under the selected assumptions through the observation time."""
    sold = opening_bookings(quote, capacity, config.seat_factor.opening_demand, sim.seed, scenario)
    return LoadObservation(sold, capacity, sold / capacity, "simulated", quote.as_of, simulation_scenario=scenario)


def seat_factor_view(reading: LoadObservation, capacity: int, days: float, config: PricingConfig, *, capacity_source: str) -> dict:
    """Return one reading with display provenance and its as-of pace comparison."""
    completed = complete_load(reading, capacity)
    expected = expected_factor(days, config.seat_factor)
    value = completed.seat_factor
    return {
        "value": value, "seats_sold": completed.seats_sold, "capacity": completed.capacity,
        "seats_remaining": completed.capacity - completed.seats_sold if completed.seats_sold is not None and completed.capacity else None,
        "source": reading.load_source, "source_label": SOURCE_LABELS[reading.load_source],
        "is_simulated": reading.load_source == "simulated",
        "simulation_scenario": reading.simulation_scenario,
        "simulation_scenario_label": (SCENARIO_LABELS.get(reading.simulation_scenario, "Original Phase 6.5")
                                      if reading.load_source == "simulated" else None),
        "expected_at_this_point": expected, "pace": pace_class(value - expected, config.seat_factor.pace_threshold) if value is not None else None,
        "as_of_ts": reading.load_asof_ts.isoformat(), "capacity_source": capacity_source,
        "seats_sold_is_estimated": reading.seats_sold is None and completed.seats_sold is not None,
        "scraper_seats_left": reading.scraper_seats_left,
    }


def seat_factor_price(price: float, median: float | None, days: float, factor: float, expected: float,
                      ceiling: int, settings: SeatFactorSettings) -> tuple[float, str]:
    """Quote from booking pace, current market position and near-departure inventory."""
    gap = factor - expected
    step = min(settings.max_step, max(settings.min_step, abs(gap) * settings.step_per_gap))
    pace = pace_class(gap, settings.pace_threshold)
    if days <= settings.close_days:
        if factor >= settings.high_factor:
            return price + max(0, ceiling - price) * settings.close_raise_to_ceiling, "High seat factor close to departure. Move toward the price ceiling."
        if factor <= settings.low_factor:
            return price * (1 - settings.close_low_cut), "Low seat factor close to departure. Reduce the fare while respecting the floor."
    if pace == "behind":
        if median is not None and price > median:
            return price * (1 - step), "Bookings are behind pace and the fare is above the market median. Reduce the fare."
        if days <= settings.late_days:
            return price * (1 - settings.late_small_cut), "Bookings are behind pace close to departure. Make a small reduction."
        return price, "Bookings are behind pace. Keep the current fare while there is time for bookings to catch up."
    if pace == "ahead" and median is not None and price <= median:
        return price * (1 + step), "Bookings are ahead of pace and the fare is at or below the market median. Increase the fare."
    return price, "Hold the fare given the current booking pace and market position."
