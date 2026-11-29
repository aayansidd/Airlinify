"""Verify that the chronological holdout separates both date axes."""

import pandas as pd

from src.pricing.models.fare_model import forward_split


def test_forward_split_disjoins_departures_scrapes_and_flight_ids():
    observations = pd.DataFrame([
        {"departure_dt": departure, "scrape_ts": scrape, "flight_id": departure.date().isoformat()}
        for departure in pd.date_range("2026-12-01", periods=10)
        for scrape in pd.date_range("2026-11-21", periods=3)
    ])
    train, test, details = forward_split(observations)
    assert train.departure_dt.max() < test.departure_dt.min()
    assert train.scrape_ts.max() < test.scrape_ts.min()
    assert set(train.flight_id).isdisjoint(test.flight_id)
    assert (len(train), len(test), details["unused_rows"]) == (2, 16, 12)
