"""Verify inventory transitions and learning in small simulated markets."""

from datetime import datetime, timedelta, timezone

from src.predict import PredictionResponse
from src.recommend import SimulatedDemandAssumptions
from src.rl import SimulatedMarket, evaluate_policy, stage_five_policy, train_q_policy


def test_evaluation_carries_remaining_seats_into_the_next_day():
    assumptions = SimulatedDemandAssumptions(base_demand=6, capacity=5, elasticity=0, lead_time_decay=0)
    market = SimulatedMarket(reference_pkr=100, days=3, assumptions=assumptions)
    states = []

    def fixed_price(days_left, seats_left):
        states.append((days_left, seats_left))
        return 100

    result = evaluate_policy(market, fixed_price, [[0.5, 0.5, 0.5]])
    assert states == [(3, 5), (2, 3), (1, 1)]
    assert result.mean_bookings == 5
    assert result.mean_revenue_pkr == 500


def test_q_learning_finds_the_one_day_optimum_at_fixed_demand():
    assumptions = SimulatedDemandAssumptions(base_demand=100, capacity=10, elasticity=0, lead_time_decay=0)
    market = SimulatedMarket(reference_pkr=100, days=1, assumptions=assumptions)
    snapshot = datetime(2026, 11, 26, tzinfo=timezone.utc)
    estimate = PredictionResponse(predicted_fare_pkr=100, lower_pkr=90, upper_pkr=110, snapshot_datetime=snapshot)
    greedy = stage_five_policy(market, estimate, snapshot + timedelta(days=1))

    learned = train_q_policy(market, episodes=600)
    assert learned(1, 10) == greedy(1, 10) == 150
    assert evaluate_policy(market, learned, [[0.5]]).mean_revenue_pkr == 1_500
