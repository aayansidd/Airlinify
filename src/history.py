"""Read and summarize observed domestic fare history for the two frontends."""

from pathlib import Path

import pandas as pd

HISTORY_PATH = Path("data/processed/fares.csv")
HISTORY_COLUMNS = ["market", "airline", "baggage_tier", "snapshot_datetime", "days_to_departure", "price_pkr"]


def read_listed_history(path: Path) -> pd.DataFrame:
    """Read fares with listed domestic prices and parse their snapshot timestamps."""
    fares = pd.read_csv(path, usecols=HISTORY_COLUMNS)
    fares["snapshot_datetime"] = pd.to_datetime(fares["snapshot_datetime"])
    return fares.loc[fares["market"].eq("domestic") & fares["price_pkr"].notna()]


def summarize_history(history: pd.DataFrame, airline: str, baggage_tier: str) -> pd.DataFrame:
    """Aggregate observed fares by whole days to departure for a carrier and tier."""
    prices = history.loc[history["airline"].eq(airline) & history["baggage_tier"].eq(baggage_tier)]
    return prices.groupby("days_to_departure", as_index=False).agg(
        median_pkr=("price_pkr", "median"),
        q1_pkr=("price_pkr", lambda series: series.quantile(0.25)),
        q3_pkr=("price_pkr", lambda series: series.quantile(0.75)),
        observations=("price_pkr", "size"),
    )
