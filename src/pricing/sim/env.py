"""A Gymnasium-style local environment for daily advisory pricing research."""

from __future__ import annotations

from bisect import bisect_right
from datetime import timedelta
from math import exp
from typing import TYPE_CHECKING

import numpy as np

from src.pricing.config import SeatFactorSettings
from src.pricing.recommend.seat_factor import expected_factor, pace_class

if TYPE_CHECKING:
    from src.pricing.recommend.service import FareQuote
    from src.pricing.sim.demand import BookingDraws

PRICE_CHANGES = (-0.10, -0.05, 0.0, 0.05, 0.10)
DAY_BANDS = (1, 3, 7, 14, 21)
SEAT_FRACTION_BANDS = (0.10, 0.25, 0.50, 0.75)
PRICE_INDEX_BANDS = (0.90, 0.98, 1.02, 1.10)
PACE_BANDS = ("behind", "on_pace", "ahead")
STATE_SHAPE = (len(DAY_BANDS) + 1, len(SEAT_FRACTION_BANDS) + 1, len(PRICE_INDEX_BANDS) + 1, 7, len(PACE_BANDS))
State = tuple[int, int, int, int, int]
DEFAULT_SEAT_SETTINGS = SeatFactorSettings()


def pricing_state(days: float, remaining: int, capacity: int, price: float, median: float, weekday: int,
                  settings: SeatFactorSettings, expected: float) -> State:
    """Bucket the time, inventory fraction and price index, plus booking-day weekday."""
    factor = 1 - remaining / capacity
    return (bisect_right(DAY_BANDS, days), bisect_right(SEAT_FRACTION_BANDS, factor),
            bisect_right(PRICE_INDEX_BANDS, price / median), weekday,
            PACE_BANDS.index(pace_class(factor - expected, settings.pace_threshold)))


def initial_state(quote: FareQuote, capacity: int, opening_seats: int = 0, settings: SeatFactorSettings = DEFAULT_SEAT_SETTINGS,
                  days: float | None = None) -> State:
    """Represent the first quote with current seat factor and pace."""
    lead = quote.days if days is None else days
    return pricing_state(lead, capacity - opening_seats, capacity, quote.current, quote.market["median"] or quote.expected,
                         (quote.departure - timedelta(days=lead)).weekday(), settings, expected_factor(lead, settings))


class PricingEnv:
    """Replay one seeded booking path, sharing rivals and arrivals across policies."""

    def __init__(self, quote: FareQuote, draws: BookingDraws, episode: int, sensitivity: float, *, opening_seats: int = 0,
                 seat_settings: SeatFactorSettings = DEFAULT_SEAT_SETTINGS):
        self.quote = quote
        self.draws = draws
        self.episode = episode
        self.sensitivity = sensitivity * draws.sensitivity_factor
        self.horizon = draws.reference.shape[1]
        self.day = 0
        self.opening_seats = opening_seats
        self.remaining = draws.capacity - opening_seats
        self.seat_settings = seat_settings
        self.expected_curve = [expected_factor(quote.days - day, seat_settings) for day in range(self.horizon)]
        self.price = quote.current

    @property
    def active(self) -> bool:
        """Indicate that the horizon and simulated inventory allow another day."""
        return self.day < self.horizon and self.remaining > 0

    @property
    def days_remaining(self) -> float:
        """Return fractional days left as of the current decision."""
        return self.quote.days - self.day

    @property
    def rival_median(self) -> float:
        """Show the public median at launch and a simulated rival median on later days."""
        if self.day == 0:
            return self.quote.market["median"] or self.quote.expected
        return float(self.draws.reference[self.episode, self.day])

    @property
    def rival_lowest(self) -> float:
        """Show the public lowest comparable fare first, then a simulated rival fare."""
        if self.day == 0:
            return self.quote.market["lowest"] or self.quote.expected
        return float(self.draws.lowest[self.episode, self.day])

    def _state(self) -> State:
        return pricing_state(self.days_remaining, self.remaining, self.draws.capacity, self.price, self.rival_median,
                             (self.quote.as_of + timedelta(days=self.day)).weekday(), self.seat_settings, self.expected_curve[self.day])

    def reset(self) -> tuple[State | None, dict]:
        """Restart the same replay without redrawing randomness."""
        self.day = 0
        self.remaining = self.draws.capacity - self.opening_seats
        self.price = self.quote.current
        return (self._state() if self.active else None), {}

    def step(self, action: int) -> tuple[State | None, float, bool, bool, dict]:
        """Choose a relative change and receive that day's simulated PKR revenue."""
        if not 0 <= action < len(PRICE_CHANGES):
            raise ValueError("Choose one of the five relative price actions.")
        return self.quote_step(self.price * (1 + PRICE_CHANGES[action]))

    def quote_step(self, proposed: float) -> tuple[State | None, float, bool, bool, dict]:
        """Book a day at an arbitrary bounded quote, also used for baseline rules."""
        if not self.active:
            raise RuntimeError("This simulated episode has ended. Reset it before stepping again.")
        self.price = self.quote.clip_price(proposed)
        rival = self.draws.reference[self.episode, self.day]
        logit = self.draws.urgency[self.day] - self.sensitivity * (self.price / rival - 1)
        probability = 1 / (1 + exp(-max(-700.0, min(700.0, logit))))
        possible = np.count_nonzero(
            self.draws.arrivals_mask[self.episode, self.day] & (self.draws.purchase_uniforms[self.episode, self.day] < probability)
        )
        sold = min(self.remaining, int(possible))
        self.remaining -= sold
        self.day += 1
        return (self._state() if self.active else None), self.price * sold, not self.active, False, {"seats_sold": sold}
