"""Check seed reproducibility, simulated price sensitivity, and inventory limits."""

from datetime import datetime

import numpy as np

from src.pricing.sim.demand import SimulatorSettings, simulated_draws


def test_simulated_sales_are_reproducible_price_sensitive_and_capacity_capped():
    settings = SimulatorSettings(capacity_by_airline={"PIA": 20}, capacity_by_flight={"ISB-KHI/f1": 8})
    capacity = settings.seats("PIA", "f1", "ISB-KHI")
    assert capacity == 8
    assert settings.seats("PIA", "f1", "ISB-LHE") == 20
    arguments = {
        "departure": datetime(2026, 12, 5, 19), "days_to_departure": 2.5,
        "expected_fare": 30_000, "capacity": capacity, "rivals": 3,
        "scenarios": 1000, "settings": settings, "seed": 17,
    }
    draws = simulated_draws(**arguments)
    cheap = draws.bookings(22_000, settings.price_sensitivity)
    expensive = draws.bookings(49_000, settings.price_sensitivity)
    assert cheap.mean() > expensive.mean()
    assert cheap.max() <= capacity
    assert np.all(cheap >= expensive)
    assert np.array_equal(cheap, simulated_draws(**arguments).bookings(22_000, settings.price_sensitivity))
    same_day = simulated_draws(**{**arguments, "days_to_departure": 0})
    assert not same_day.bookings(22_000, settings.price_sensitivity).any()
