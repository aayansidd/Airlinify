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


def test_served_fare_is_the_median_baseline_when_it_has_lower_error():
    from src.pricing.models.fare_model import BASELINE_NAME, MedianBaseline, predict_expected_fare

    train = pd.DataFrame({
        "airline": ["PIA"] * 4, "fare_class": ["nil"] * 4,
        "days_to_departure": [1.0, 2.0, 10.0, 20.0], "price_pkr": [40_000, 44_000, 30_000, 28_000],
    })
    baseline = MedianBaseline().fit(train)
    model = {"baseline": baseline, "estimator": None, "metadata": {"served_model": BASELINE_NAME}}
    near = predict_expected_fare({"airline": "PIA", "fare_class": "nil", "days_to_departure": 1.5}, model)
    far = predict_expected_fare({"airline": "PIA", "fare_class": "nil", "days_to_departure": 12.0}, model)
    unseen = predict_expected_fare({"airline": "AirSial", "fare_class": "nil", "days_to_departure": 5.0}, model)
    assert (near, far) == (42_000.0, 30_000.0)
    assert unseen == 35_000.0
