"""Check source parsing, idempotent archive migration and the pace pricing rules."""

from dataclasses import replace
from datetime import datetime, timedelta

import pandas as pd
import pytest

from src.pricing.config import load_config
from src.pricing.audit.loads import save_load, saved_loads, scenario_opening
from src.pricing.audit.log import initialize
from src.pricing.data.clean import run_pipeline
from src.pricing.data.loads import LoadObservation, parse_load
from src.pricing.models.load_features import attach_real_loads, load_feature_gate
from src.pricing.recommend.seat_factor import demand_profile, expected_factor, seat_factor_price, simulated_opening
from src.pricing.recommend.service import FareQuote, price_move, seat_factor_advice
from src.pricing.sim.scenarios import SCENARIO_LABELS


@pytest.mark.parametrize("value,expected", [("-", None), ("Skipped", None), ("N/A", None), ("", None),
                                            ("120/150", .8), ("78%", .78), ("125", None), ("0", None)])
def test_source_formats(value, expected):
    observed = parse_load({"dcs_load": value}, datetime(2026, 11, 22))
    if value in {"-", "Skipped", "N/A", ""}:
        assert observed is None
    else:
        assert observed.load_source == "dcs" and observed.seat_factor == expected
        if value.isdigit():
            assert observed.seats_sold == int(value)


def test_future_dcs_data_enriches_archive_duplicates_and_retains_scraper_hint(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    common = dict(origin="ISB", destination="KHI", airline="PIA", flight_code="PK-301", departure_dt="2026-12-05T10:00:00",
                  baggage="20kg", tier_name="Value", price="30000")
    dated = {**common, "scrape_ts": "2026-11-22T10:00:00"}
    pd.DataFrame([{**dated, "seats_left": 4}]).to_csv(raw / "a.csv", index=False)
    output, report = tmp_path / "fares.csv", tmp_path / "report.md"
    original = run_pipeline(raw, output, report)
    assert original.iloc[0]["load_source"] == "scraper" and pd.isna(original.iloc[0]["seat_factor"])
    pd.DataFrame([{**dated, "DCS LOAD": "75/150"}]).to_csv(raw / "b.csv", index=False)
    pd.DataFrame([{**dated, "DCS LOAD": "60%", "load_asof_ts": "2026-11-23T10:00:00"}]).to_csv(raw / "c.csv", index=False)
    result = run_pipeline(raw, output, report)
    assert result.attrs["refresh"]["enriched_load_rows"] == 1 and len(result) == 2
    assert result.iloc[0]["scraper_seats_left"] == 4
    assert list(result["seat_factor"]) == [.50, .60]
    saved = output.read_bytes()
    assert run_pipeline(raw, output, report).attrs["refresh"]["enriched_load_rows"] == 0
    assert output.read_bytes() == saved
    tagged = attach_real_loads(result, load_config(), tmp_path / "audit.db")
    config = load_config().model_copy(update={"use_load_in_fare_model": True})
    enabled, count, reason = load_feature_gate(tagged.loc[tagged["price_pkr"].notna()], config)
    assert not enabled and count == 1 and "200 required" in reason
    assert tagged.iloc[0]["real_seat_factor"] == .50


def test_pace_rule_uses_market_position_gap_and_near_departure_factor():
    config = load_config().seat_factor
    expected = expected_factor(9, config)
    def price(factor, median=28_000, days=9):
        return seat_factor_price(30_000, median, days, factor, expected, 40_000, config)[0]

    assert price(.1) < price(.4) < 30_000
    assert price(.4, 31_000) == 30_000
    assert price(.8, 31_000) > 30_000
    assert price(.8) == 30_000
    assert price(.89, days=5) > 30_000
    assert price(.2, 31_000, 5) < 30_000


def fixture_quote(price: int) -> FareQuote:
    departure = datetime(2026, 12, 11, 14)
    return FareQuote("2026-12-11_14:00:00_PK-301", "ISB-KHI", departure, departure - timedelta(days=14), 14,
                     price, 30_000, 21_000, 45_000, {"median": 30_000}, price / 30_000, {})


def test_seeded_opening_independent_of_benchmark_and_monotonic_in_price():
    config = load_config()
    sim = demand_profile(config)
    shifted = config.model_copy(update={"seat_factor": config.seat_factor.model_copy(update={"booking_curve": {0: .6, 45: 0}})})
    for scenario in SCENARIO_LABELS:
        cheap = simulated_opening(fixture_quote(23_000), 150, config, sim, scenario)
        expensive = simulated_opening(fixture_quote(36_000), 150, config, sim, scenario)
        assert cheap.seats_sold > expensive.seats_sold
        assert cheap == simulated_opening(fixture_quote(23_000), 150, shifted, sim, scenario)
        assert 0 <= cheap.seats_sold <= 150 and cheap.simulation_scenario == scenario
        later = replace(fixture_quote(23_000), days=13.25)
        assert simulated_opening(later, 150, config, sim, scenario).seats_sold >= cheap.seats_sold


def test_opening_storage_preserves_the_legacy_estimate_and_first_scenario_snapshot(tmp_path):
    path = tmp_path / "audit.db"
    initialize(path)
    quote = fixture_quote(25_000)
    old = LoadObservation(60, 150, .4, "simulated", quote.as_of)
    legacy = save_load(path, quote.route, quote.identity, old)
    config = load_config()
    estimate = simulated_opening(quote, 150, config, demand_profile(config), "stress_test")
    assert scenario_opening(path, quote.route, quote.identity, "stress_test", "profile", estimate) == estimate
    revised = replace(estimate, seats_sold=150, seat_factor=1, load_asof_ts=quote.as_of + timedelta(days=1))
    assert scenario_opening(path, quote.route, quote.identity, "stress_test", "profile", revised) == estimate
    assert saved_loads(path, quote.route, quote.identity) == [legacy]


def test_unchanged_price_after_rounding_is_reported_as_a_hold():
    assert price_move(26_117.5, 26_118) == ("hold", 0.0)


@pytest.mark.parametrize("days,factor,price,expected", [
    (14, .20, 33_000, "decrease"), (14, .20, 27_000, "hold"), (14, .80, 27_000, "increase"),
    (14, .80, 30_000, "increase"), (14, .80, 33_000, "hold"), (3, .95, 33_000, "increase"),
    (7, 0, 30_000, "decrease"), (7, 1, 33_000, "increase"), (14, .45, 30_000, "hold"),
])
def test_shared_advisory_behaviour_and_guardrails(days, factor, price, expected):
    settings = load_config()
    quote = fixture_quote(price)
    advice = seat_factor_advice(quote, days, factor, settings)
    assert advice["action"] == expected
    for limit in (replace(quote, low=quote.current), replace(quote, high=quote.current)):
        bounded = seat_factor_advice(limit, days, factor, settings)["recommended_price"]
        assert limit.low <= bounded <= limit.high
