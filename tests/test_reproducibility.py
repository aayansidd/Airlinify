"""Reproducibility: the fingerprint ignores row order and studies ignore the local audit database."""

import inspect

import pandas as pd

from src.pricing.data.clean import data_summary
from src.pricing.rl import evaluate as rl_evaluate
from src.pricing.sim import evaluate as sim_evaluate


def test_data_fingerprint_ignores_row_order(tmp_path):
    rows = pd.DataFrame({
        "scrape_ts": pd.to_datetime(["2026-12-01 10:00", "2026-12-02 10:00", "2026-12-03 10:00"]),
        "departure_dt": pd.to_datetime(["2026-12-20 10:00"] * 3),
        "origin": ["ISB"] * 3, "destination": ["KHI"] * 3, "price_pkr": [30_000.0, 31_000.0, 32_000.0],
    })
    first, second = tmp_path / "a.csv", tmp_path / "b.csv"
    rows.to_csv(first, index=False)
    rows.iloc[::-1].to_csv(second, index=False, lineterminator="\r\n")
    assert data_summary(rows, first)["data_hash"] == data_summary(rows, second)["data_hash"]
    rows.assign(price_pkr=[30_000.0, 31_000.0, 32_001.0]).to_csv(second, index=False)
    assert data_summary(rows, first)["data_hash"] != data_summary(rows, second)["data_hash"]


def test_policy_studies_do_not_read_the_audit_database():
    for module in (rl_evaluate, sim_evaluate):
        source = inspect.getsource(module)
        assert "saved_loads" not in source and "AUDIT_PATH" not in source, module.__name__
