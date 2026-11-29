"""Learn the revenue value of each action in the simulated pricing states."""

from collections.abc import Iterable

import numpy as np

from src.pricing.config import RLSettings
from src.pricing.sim.env import PRICE_CHANGES, STATE_SHAPE, PricingEnv, State

Q_SHAPE = (*STATE_SHAPE, len(PRICE_CHANGES))
HOLD = PRICE_CHANGES.index(0.0)


def greedy_action(q_table: np.ndarray, state: State) -> int:
    """Pick the estimated best action, preferring hold if it ties for best."""
    scores = q_table[state]
    best = int(scores.argmax())
    return HOLD if scores[HOLD] == scores[best] else best


def train_q_table(episodes: Iterable[PricingEnv], settings: RLSettings, rng: np.random.Generator) -> np.ndarray:
    """Train with decaying epsilon-greedy exploration and daily simulated revenue."""
    q_table = np.zeros(Q_SHAPE)
    for i, env in enumerate(episodes):
        progress = min(1, i / max(1, settings.training_episodes - 1))
        epsilon = (1 - progress) * settings.initial_exploration + progress * settings.final_exploration
        state, _ = env.reset()
        while state is not None:
            action = int(rng.integers(len(PRICE_CHANGES))) if rng.random() < epsilon else greedy_action(q_table, state)
            next_state, reward, _, _, _ = env.step(action)
            target = reward if next_state is None else reward + settings.discount * q_table[next_state].max()
            scores = q_table[state]
            scores[action] += settings.learning_rate * (target - scores[action])
            state = next_state
    return q_table
