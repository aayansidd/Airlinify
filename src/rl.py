"""Compare pricing policies in a multi-day simulation built on Stage 5 demand."""

import argparse
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from math import ceil, floor
from random import Random
from statistics import fmean, pstdev

from src.predict import PredictionRequest, PredictionResponse, load_fare_model, predict_fare
from src.recommend import (
    MAX_PRICE_RATIO,
    MIN_PRICE_RATIO,
    SimulatedDemandAssumptions,
    recommend_price,
    simulate_demand,
)

TRAIN_SEED = 42
EVALUATION_SEED = 43
LEARNING_RATE = 0.15
MIN_EXPLORATION = 0.05
PricePolicy = Callable[[int, int], int]


class SimulatedMarket:
    """A booking horizon with one simulated pricing decision per day."""

    def __init__(self, reference_pkr: int, days: int, assumptions: SimulatedDemandAssumptions) -> None:
        """Set the market reference, price actions, and daily demand assumptions."""
        if reference_pkr < 1 or days < 1:
            raise ValueError("The simulation needs a positive reference fare and at least one booking day")
        self.reference_pkr = reference_pkr
        self.days = days
        self.capacity = assumptions.capacity
        minimum = ceil(reference_pkr * MIN_PRICE_RATIO)
        maximum = floor(reference_pkr * MAX_PRICE_RATIO)
        self.price_grid = sorted({
            min(maximum, max(minimum, round(reference_pkr * tenth / 10)))
            for tenth in range(5, 16)
        })
        self.daily_assumptions = [
            assumptions.model_copy(update={"base_demand": assumptions.base_demand / days, "capacity": seats})
            for seats in range(self.capacity + 1)
        ]

    def bookings(self, days_left: int, seats_left: int, price_pkr: int, uniform_draw: float) -> int:
        """Stochastically round Stage 5 expected bookings to seats sold in the simulation."""
        expected = simulate_demand(price_pkr, self.reference_pkr, days_left, self.daily_assumptions[seats_left])
        return min(seats_left, floor(expected + uniform_draw))


def train_q_policy(market: SimulatedMarket, episodes: int, seed: int = TRAIN_SEED) -> PricePolicy:
    """Learn undiscounted revenue for each day, inventory, and price action."""
    if episodes < 1:
        raise ValueError("Use at least one training episode")
    rng = Random(seed)
    # max() keeps the first action for equal Q-values.
    actions = sorted(market.price_grid, key=lambda price: (abs(price - market.reference_pkr), price))
    action_indexes = range(len(actions))
    q_values = defaultdict(lambda: [0.0] * len(actions))

    for episode in range(episodes):
        days_left, seats_left = market.days, market.capacity
        # Exploring starts expose the table to different inventories later in the booking window.
        if episode % 2:
            days_left = rng.randint(1, market.days)
            seats_left = rng.randint(0, market.capacity)
        epsilon = max(MIN_EXPLORATION, 1.0 - episode / episodes)
        for day in range(days_left, 0, -1):
            if seats_left == 0:
                break
            values = q_values[day, seats_left]
            if rng.random() < epsilon:
                action = rng.randrange(len(actions))
            else:
                action = max(action_indexes, key=values.__getitem__)

            price = actions[action]
            sold = market.bookings(day, seats_left, price, rng.random())
            seats_left -= sold
            future = max(q_values[day - 1, seats_left]) if day > 1 and seats_left else 0.0
            values[action] += LEARNING_RATE * (price * sold + future - values[action])

    def policy(days_left: int, seats_left: int) -> int:
        values = q_values.get((days_left, seats_left))
        if values is None:
            return market.reference_pkr
        return actions[max(action_indexes, key=values.__getitem__)]

    return policy


def stage_five_policy(market: SimulatedMarket, estimate: PredictionResponse, departure: datetime) -> PricePolicy:
    """Run the Stage 5 one-day revenue maximizer at each simulated state."""
    @cache
    def policy(days_left: int, seats_left: int) -> int:
        daily_estimate = estimate.model_copy(update={"snapshot_datetime": departure - timedelta(days=days_left)})
        decision = recommend_price(daily_estimate, departure, market.daily_assumptions[seats_left])
        return decision.recommended_price_pkr

    return policy


@dataclass(frozen=True)
class SimulationResult:
    """Per-flight revenue and bookings summarized over simulated episodes."""

    mean_revenue_pkr: float
    revenue_sd_pkr: float
    mean_bookings: float


def evaluate_policy(
    market: SimulatedMarket, policy: PricePolicy, booking_draws: Sequence[Sequence[float]]
) -> SimulationResult:
    """Evaluate a pricing policy using the supplied independent episode draws."""
    revenues, bookings = [], []
    for episode_draws in booking_draws:
        seats_left = market.capacity
        revenue = 0
        for days_left, draw in zip(range(market.days, 0, -1), episode_draws, strict=True):
            if seats_left == 0:
                break
            price = policy(days_left, seats_left)
            sold = market.bookings(days_left, seats_left, price, draw)
            revenue += price * sold
            seats_left -= sold
        revenues.append(revenue)
        bookings.append(market.capacity - seats_left)
    return SimulationResult(fmean(revenues), pstdev(revenues), fmean(bookings))


def main() -> None:
    """Train tabular Q-learning and compare three policies in one simulated market."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--airline", required=True)
    parser.add_argument("--baggage-tier", required=True)
    parser.add_argument("--departure-date", required=True)
    parser.add_argument("--departure-time", required=True)
    parser.add_argument("--days", type=int, default=14, help="Number of days available to set prices")
    parser.add_argument("--train-episodes", type=int, default=30_000)
    parser.add_argument("--evaluation-episodes", type=int, default=1_000)
    defaults = SimulatedDemandAssumptions()
    parser.add_argument("--base-demand", type=float, default=defaults.base_demand)
    parser.add_argument("--elasticity", type=float, default=defaults.elasticity)
    parser.add_argument("--capacity", type=int, default=defaults.capacity)
    parser.add_argument("--lead-time-decay", type=float, default=defaults.lead_time_decay)
    args = parser.parse_args()
    if min(args.days, args.train_episodes, args.evaluation_episodes) < 1:
        parser.error("--days, --train-episodes, and --evaluation-episodes must be positive")

    try:
        assumptions = SimulatedDemandAssumptions(
            base_demand=args.base_demand, elasticity=args.elasticity,
            capacity=args.capacity, lead_time_decay=args.lead_time_decay,
        )
        flight = PredictionRequest(
            airline=args.airline, baggage_tier=args.baggage_tier,
            departure_date=args.departure_date, departure_time=args.departure_time,
        )
        departure = flight.departure_datetime
        flight = flight.model_copy(update={"snapshot": departure - timedelta(days=args.days)})
        estimate = predict_fare(load_fare_model(), flight)
        market = SimulatedMarket(estimate.predicted_fare_pkr, args.days, assumptions)
    except (ValueError, OverflowError) as error:
        parser.error(str(error))

    print(f"Simulation only | {flight.airline}, {flight.baggage_tier}, departure {departure:%Y-%m-%d %H:%M} PKT")
    print(f"Market reference PKR {market.reference_pkr:,} held fixed over {market.days} booking days")
    print(
        f"Simulated assumptions | base demand {assumptions.base_demand:g}, "
        f"elasticity {assumptions.elasticity:g}, capacity {assumptions.capacity}, "
        f"lead-time decay {assumptions.lead_time_decay:g}/day"
    )
    print(f"Q-learning price grid (PKR): {', '.join(f'{price:,}' for price in market.price_grid)}")
    print(
        f"Training: {args.train_episodes:,} episodes (seed {TRAIN_SEED}). "
        f"Evaluation: {args.evaluation_episodes:,} full-horizon episodes (seed {EVALUATION_SEED})."
    )

    learned = train_q_policy(market, args.train_episodes)
    rng = Random(EVALUATION_SEED)
    draws = [[rng.random() for _ in range(market.days)] for _ in range(args.evaluation_episodes)]
    policies = {
        "Fixed model price": lambda _days, _seats: market.reference_pkr,
        "Stage 5 daily recommender": stage_five_policy(market, estimate, departure),
        "Tabular Q-learning": learned,
    }
    print(f"\n{'Policy':<27} {'Mean sim. PKR':>15} {'SD sim. PKR':>15} {'Mean sim. bookings':>20}")
    for name, policy in policies.items():
        result = evaluate_policy(market, policy, draws)
        print(
            f"{name:<27} {result.mean_revenue_pkr:>15,.2f} "
            f"{result.revenue_sd_pkr:>15,.2f} {result.mean_bookings:>20,.2f}"
        )
    print("\nThese results hold within the specified simulator and its demand assumptions.")


if __name__ == "__main__":
    main()
