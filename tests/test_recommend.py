"""Check the simulated demand curve and whole-rupee revenue optimum."""

from datetime import datetime, timedelta, timezone
from math import exp

import pytest

from src.predict import PredictionResponse
from src.recommend import SimulatedDemandAssumptions, recommend_price, simulate_demand


def test_price_maximizes_revenue_near_capacity_transition():
    snapshot = datetime(2026, 11, 26, tzinfo=timezone.utc)
    estimate = PredictionResponse(predicted_fare_pkr=100, lower_pkr=90, upper_pkr=110, snapshot_datetime=snapshot)
    assumptions = SimulatedDemandAssumptions(base_demand=160, elasticity=2, capacity=100, lead_time_decay=0)
    result = recommend_price(estimate, snapshot + timedelta(days=1), assumptions)
    assert (result.min_price_pkr, result.max_price_pkr) == (50, 150)
    assert result.recommended_price_pkr == 126
    assert result.simulated_expected_bookings == 100
    assert result.simulated_expected_revenue_pkr == 12_600
    assert result.simulated_reference_revenue_pkr == 10_000


def test_lead_time_scales_simulated_demand():
    assumptions = SimulatedDemandAssumptions(base_demand=80, capacity=120, lead_time_decay=0.02)
    assert simulate_demand(100, 100, 10.5, assumptions) == pytest.approx(80 * exp(-0.02 * 10.5))
    early_bookings = SimulatedDemandAssumptions(base_demand=80, capacity=120, lead_time_decay=-0.10)
    assert simulate_demand(100, 100, 10_000, early_bookings) == 120


@pytest.mark.parametrize("base_demand", [0, 20])
def test_equal_simulated_revenue_prefers_market_reference(base_demand):
    snapshot = datetime(2026, 11, 26, tzinfo=timezone.utc)
    estimate = PredictionResponse(predicted_fare_pkr=100, lower_pkr=90, upper_pkr=110, snapshot_datetime=snapshot)
    assumptions = SimulatedDemandAssumptions(base_demand=base_demand, elasticity=1, capacity=100, lead_time_decay=0)
    result = recommend_price(estimate, snapshot, assumptions)
    assert result.recommended_price_pkr == 100
