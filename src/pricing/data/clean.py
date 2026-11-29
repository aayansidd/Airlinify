"""Build the append-only long fare table and report the quality of its prices."""

from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd
from filelock import FileLock

from src.pricing.config import CONFIG_PATH, load_config
from src.pricing.data.features import LONG_COLUMNS, OBSERVATION_KEY, normalize_fares
from src.pricing.data.load import load_sources

LONG_PATH = Path("data/processed/fares_long.csv")
QUALITY_PATH = Path("reports/data_quality.md")
RANDOM_SEED = 42


def read_fares(path: Path = LONG_PATH) -> pd.DataFrame:
    """Read the normalized fare table and preserve empty tier names."""
    return pd.read_csv(
        path, parse_dates=["scrape_ts", "departure_dt"], keep_default_na=False,
        na_values={"price_pkr": [""]}, float_precision="round_trip",
    )


def _append_unique(existing: pd.DataFrame, incoming: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    combined = pd.concat([existing, incoming], ignore_index=True)
    repeated = combined.loc[combined.duplicated(OBSERVATION_KEY, keep=False)]
    conflicts = repeated.groupby(OBSERVATION_KEY, dropna=False)["price_pkr"].nunique().gt(1)
    whole = combined.drop_duplicates(OBSERVATION_KEY).reset_index(drop=True)
    return whole, len(combined) - len(whole), int(conflicts.sum())


def _outliers(fares: pd.DataFrame) -> pd.DataFrame:
    prices = fares.dropna(subset=["price_pkr"]).copy()
    by_airline = prices.groupby("airline")["price_pkr"]
    q1 = by_airline.transform("quantile", q=0.25)
    q3 = by_airline.transform("quantile", q=0.75)
    iqr = q3 - q1
    flagged = (prices["price_pkr"] < q1 - 1.5 * iqr) | (prices["price_pkr"] > q3 + 1.5 * iqr)
    return prices.loc[flagged]


def _write_text(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", newline="", delete=False) as temporary:
        temporary.write(contents)
        staged = Path(temporary.name)
    try:
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def _quality_report(fares: pd.DataFrame, sources: list[dict], late: int, duplicates: int, conflicts: int) -> str:
    flagged = _outliers(fares)
    missing = int(fares["price_pkr"].isna().sum())
    lines = [
        "# Fare data quality", "",
        f"- {len(fares):,} retained observations across {fares['flight_id'].nunique():,} flights.",
        f"- {missing:,} missing prices ({missing / len(fares):.2%}).",
        f"- {late:,} post-departure observations excluded.",
        f"- {duplicates:,} repeated incoming observation rows skipped.",
        f"- {conflicts:,} observation keys with disagreeing listed prices. The first retained row takes precedence.",
        f"- {len(flagged):,} fares flagged by the per-airline 1.5× IQR rule. All remain in the fare table.",
        f"- Departure coverage {fares['departure_dt'].min().date()} to {fares['departure_dt'].max().date()}.",
        f"- Scrape coverage {fares['scrape_ts'].min()} to {fares['scrape_ts'].max()} "
        f"({fares['scrape_ts'].nunique()} timestamps across {fares['scrape_ts'].dt.date.nunique()} days).",
        "", "Prices are public listings and the sample values have yet to be verified against Sastaticket.",
        "", "## Sources", "",
        "| File | Incoming rows |", "| --- | ---: |",
        *(f"| {source['file']} | {source['rows']:,} |" for source in sources),
        "", "## Flagged fares", "",
        "| Airline | Flight ID | Fare class | Scrape time (PKT) | PKR |",
        "| --- | --- | --- | --- | ---: |",
    ]
    for row in flagged.itertuples():
        lines.append(f"| {row.airline} | {row.flight_id} | {row.fare_class} | {row.scrape_ts} | {row.price_pkr:,.2f} |")
    return "\n".join(lines) + "\n"


def run_pipeline(
    raw_dir: Path = Path("data/raw"),
    output: Path = LONG_PATH,
    report: Path = QUALITY_PATH,
    config_path: Path = CONFIG_PATH,
) -> pd.DataFrame:
    """Normalize, append, and report observations from both approved formats."""
    settings = load_config(config_path)
    raw, sources = load_sources(raw_dir)
    incoming, late_csv = normalize_fares(raw, settings.domestic_airlines)
    late = late_csv + sum(source["after_departure"] for source in sources)
    output.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{output}.lock"):
        existing = read_fares(output) if output.exists() else incoming.iloc[:0]
        fares, duplicates, conflicts = _append_unique(existing, incoming)
        if fares.empty:
            raise ValueError("No observations remain after cleaning")
        if len(fares) > len(existing):
            _write_text(output, fares.to_csv(index=False, date_format="%Y-%m-%dT%H:%M:%S.%f"))
        _write_text(report, _quality_report(fares, sources, late, duplicates, conflicts))
    return fares[LONG_COLUMNS]


def spot_check(fares: pd.DataFrame) -> str:
    """Print a deterministic ten-row sample of listed prices for manual verification."""
    rows = fares.dropna(subset=["price_pkr"])
    columns = ["departure_dt", "airline", "flight_code", "fare_class", "price_pkr", "scrape_ts"]
    return rows.sample(n=min(10, len(rows)), random_state=RANDOM_SEED)[columns].to_string(index=False)
