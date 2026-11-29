"""Check source parsing, idempotent archive migration and the pace pricing rules."""

from datetime import datetime

import pandas as pd
import pytest

from src.pricing.config import load_config
from src.pricing.data.clean import run_pipeline
from src.pricing.data.loads import parse_load
from src.pricing.models.load_features import attach_real_loads, load_feature_gate
from src.pricing.recommend.seat_factor import expected_factor, seat_factor_price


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
