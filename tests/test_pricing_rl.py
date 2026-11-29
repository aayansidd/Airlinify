"""Check inventory, state, reproducibility, and the forward study split."""

from dataclasses import replace
from datetime import date, datetime, timedelta

import numpy as np

from src.pricing.config import RLSettings
from src.pricing.recommend.service import FareQuote
from src.pricing.rl.evaluate import split_quotes
from src.pricing.rl.qlearn import greedy_action, train_q_table
from src.pricing.sim.demand import BookingDraws
from src.pricing.sim.env import PricingEnv, initial_state


def _quote(days: float = 2.5) -> FareQuote:
    departure = datetime(2026, 12, 5, 19)
    return FareQuote("flight", "ISB-KHI", departure, departure - timedelta(days=days), days, 30_000, 30_000,
                     25_000, 35_000, {"median": 29_000, "lowest": 28_000}, 30 / 29, {})


def _draws(capacity: int, horizon: int) -> BookingDraws:
    return BookingDraws(capacity, np.full((1, horizon), 30_000), np.full((1, horizon), 28_000),
                        np.zeros((1, horizon, 2)), np.ones((1, horizon, 2), dtype=bool), np.zeros(horizon), 1.0)


def test_daily_environment_carries_inventory_and_enforces_guardrails():
    quote, draws = _quote(), _draws(capacity=3, horizon=3)
    env = PricingEnv(quote, draws, episode=0, sensitivity=3.0)
    state, _ = env.reset()
    assert state == initial_state(quote, 3)
    state, revenue, terminal, truncated, info = env.quote_step(90_000)
    assert state is not None and not terminal and not truncated
    assert info["seats_sold"] == 2 and revenue == 70_000
    assert env.days_remaining == 1.5 and env.remaining == 1
    _, revenue, terminal, truncated, info = env.quote_step(1)
    assert terminal and not truncated and env.remaining == 0
    assert info["seats_sold"] == 1 and revenue == 25_000
    assert env.reset()[0] == initial_state(quote, 3)


def test_q_learning_is_seeded_and_learns_a_profitable_step():
    quote, draws = _quote(0.5), _draws(capacity=3, horizon=1)
    settings = RLSettings(training_episodes=500)

    def train():
        return train_q_table((PricingEnv(quote, draws, 0, 3.0) for _ in range(settings.training_episodes)),
                             settings, np.random.default_rng(12))

    table = train()
    assert np.array_equal(table, train())
    assert greedy_action(table, initial_state(quote, 3)) == 4  # +10%, with identical Simulated sales at every price.


def test_rl_splits_whole_departure_dates_forward():
    quote = _quote()
    quotes = [replace(quote, identity=f"{day}-{flight}", departure=quote.departure + timedelta(days=day))
              for day in range(5) for flight in range(2)]
    train, tune, test = split_quotes(quotes, date(2026, 12, 8))
    assert [len(group) for group in (train, tune, test)] == [4, 2, 4]
    assert train[-1].departure < tune[0].departure < test[0].departure
