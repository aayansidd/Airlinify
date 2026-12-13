"""Build the append-only long fare table and report the quality of its prices."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile

import pandas as pd
from filelock import FileLock

from src.pricing.config import CONFIG_PATH, load_config
from src.pricing.data.features import LONG_COLUMNS, OBSERVATION_KEY
from src.pricing.data.load import load_sources, raw_file_inventory
from src.pricing.data.loads import LOAD_COLUMNS, REAL_SOURCES, coerce_load_types

RAW_DIR = Path("data/raw")
LONG_PATH = Path("data/processed/fares_long.csv")
QUALITY_PATH = Path("reports/data_quality.md")
RANDOM_SEED = 42
ROUTE_KEY = ["origin", "destination", *OBSERVATION_KEY]


def read_fares(path: Path = LONG_PATH) -> pd.DataFrame:
    """Read the normalized fare table and preserve empty tier names."""
    fares = pd.read_csv(
        path, parse_dates=["scrape_ts", "departure_dt"], keep_default_na=False,
        na_values={"price_pkr": [""]}, float_precision="round_trip",
    )
    for column in LOAD_COLUMNS:
        if column not in fares:
            fares[column] = "" if column == "load_source" else None
    coerce_load_types(fares)
    return fares


def _append_unique(existing: pd.DataFrame, incoming: pd.DataFrame) -> tuple[pd.DataFrame, int, int, int]:
    combined = incoming if existing.empty else existing if incoming.empty else pd.concat([existing, incoming], ignore_index=True)
    repeated = combined.loc[combined.duplicated(ROUTE_KEY, keep=False)]
    conflicts = repeated.groupby(ROUTE_KEY, dropna=False)["price_pkr"].nunique().gt(1)
    whole = combined.drop_duplicates(ROUTE_KEY).reset_index(drop=True)
    enrichment = 0
    real = combined["load_source"].isin(REAL_SOURCES)
    if combined["load_source"].ne("").any():
        loaded = pd.concat([combined.loc[real], combined.loc[~real & combined["load_source"].ne("")]])
        supplement = whole[ROUTE_KEY].merge(loaded[ROUTE_KEY + LOAD_COLUMNS].drop_duplicates(ROUTE_KEY), how="left", on=ROUTE_KEY)
        add = supplement["load_source"].notna() & (whole["load_source"].eq("") | (
            whole["load_source"].eq("scraper") & supplement["load_source"].isin(REAL_SOURCES)))
        hint = whole["scraper_seats_left"].isna() & supplement["scraper_seats_left"].notna()
        enrichment = int((add | hint).sum())
        for column in LOAD_COLUMNS[:-1]:
            whole[column] = whole[column].where(~add, supplement[column])
        whole["scraper_seats_left"] = whole["scraper_seats_left"].where(~hint, supplement["scraper_seats_left"])
    return whole, len(combined) - len(whole), int(conflicts.sum()), enrichment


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
        f"- {duplicates:,} repeated observation rows in the raw files (the same scrape, flight, fare class and tier more than once) kept once.",
        f"- {conflicts:,} observation keys with disagreeing listed prices. The first retained row takes precedence.",
        f"- {len(fares.loc[fares['load_source'].isin(REAL_SOURCES), ['origin', 'destination', 'flight_id', 'load_asof_ts']].drop_duplicates()):,} distinct real load observations.",
        f"- {fares['scraper_seats_left'].notna().sum():,} rows with weak scraper inventory hints.",
        f"- {len(flagged):,} fares flagged by the per-airline 1.5× IQR rule. All remain in the fare table.",
        f"- Departure coverage {fares['departure_dt'].min().date()} to {fares['departure_dt'].max().date()}.",
        f"- Scrape coverage {fares['scrape_ts'].min()} to {fares['scrape_ts'].max()} "
        f"({fares['scrape_ts'].nunique()} timestamps across {fares['scrape_ts'].dt.date.nunique()} days).",
        "", "Prices are public listings and the sample values have yet to be verified against Sastaticket.",
        "", "## Sources", "",
        "| File / sheet | Status | Incoming rows | Reason |", "| --- | --- | ---: | --- |",
        *(f"| {source['file']} | {source['status']} | {source.get('rows', 0):,} | "
          f"{source.get('reason', '').replace('|', '/').replace(chr(10), ' ')} |" for source in sources),
        "", "## Flagged fares", "",
        "| Airline | Flight ID | Fare class | Scrape time (PKT) | PKR |",
        "| --- | --- | --- | --- | ---: |",
    ]
    for row in flagged.sort_values(["airline", "flight_id", "fare_class", "scrape_ts", "price_pkr"]).itertuples():
        lines.append(f"| {row.airline} | {row.flight_id} | {row.fare_class} | {row.scrape_ts} | {row.price_pkr:,.2f} |")
    return "\n".join(lines) + "\n"


def run_pipeline(
    raw_dir: Path = RAW_DIR,
    output: Path = LONG_PATH,
    report: Path = QUALITY_PATH,
    config_path: Path = CONFIG_PATH,
) -> pd.DataFrame:
    """Normalize, append, and report observations from both approved formats."""
    settings = load_config(config_path)
    inventory = raw_file_inventory(raw_dir)
    incoming, sources = load_sources(raw_dir, settings.domestic_airlines)
    read_files = {source["file"].split(" / ", maxsplit=1)[0] for source in sources if source["status"] == "Read"}
    late = sum(source.get("after_departure", 0) for source in sources)
    output.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{output}.lock"):
        migrate = False
        if output.exists():
            with output.open(encoding="utf-8") as saved:
                migrate = not set(LOAD_COLUMNS).issubset(saved.readline().strip().split(","))
            existing = read_fares(output)
        else:
            existing = incoming.iloc[:0]
        fares, duplicates, conflicts, enriched = _append_unique(existing, incoming)
        if fares.empty:
            detail = ", ".join(f"{source['file']}: {source.get('reason', 'no eligible rows')}" for source in sources)
            raise ValueError(f"No observations remain after cleaning. {detail or 'No source files found.'}")
        if migrate:
            backup = output.with_suffix(".pre_seat_factor.csv")
            if not backup.exists():
                copyfile(output, backup)
        if migrate or enriched or len(fares) > len(existing):
            _write_text(output, fares.to_csv(index=False, date_format="%Y-%m-%dT%H:%M:%S.%f"))
        # Count repeats within the raw files only, so the report does not depend on how many times they were loaded.
        raw_repeats = int(incoming.duplicated(ROUTE_KEY).sum())
        _write_text(report, _quality_report(fares, sources, late, raw_repeats, conflicts))
        summary = {**data_summary(fares, output), "last_refreshed": datetime.now(UTC).isoformat(),
                   "new_rows": len(fares) - len(existing), "enriched_load_rows": enriched, "sources": sources,
                   "raw_inventory": {name: version for name, version in inventory.items() if name in read_files}}
        _write_text(output.with_suffix(".refresh.json"), json.dumps(summary, indent=2))
        fares.attrs["refresh"] = summary
    return fares[LONG_COLUMNS]


def data_summary(fares: pd.DataFrame, path: Path = LONG_PATH) -> dict:
    """Describe the persisted snapshots and the fingerprint used for model freshness."""
    # Hash the header plus the sorted data lines, so the fingerprint depends on the rows and not on
    # the order they were appended in (an incremental archive and a fresh rebuild hash the same).
    header, *lines = path.read_bytes().replace(b"\r\n", b"\n").rstrip(b"\n").split(b"\n")
    digest = hashlib.sha256(b"\n".join([header, *sorted(lines)])).hexdigest()
    return {
        "data_hash": digest,
        "rows": len(fares),
        "scrape_days": int(fares["scrape_ts"].dt.normalize().nunique()),
        "departure_start": fares["departure_dt"].min().date().isoformat(),
        "departure_end": fares["departure_dt"].max().date().isoformat(),
        "routes": [f"{origin}-{destination}" for origin, destination in sorted(
            fares[["origin", "destination"]].drop_duplicates().itertuples(index=False, name=None)
        )],
    }


def spot_check(fares: pd.DataFrame) -> str:
    """Print a deterministic ten-row sample of listed prices for manual verification."""
    rows = fares.dropna(subset=["price_pkr"])
    columns = ["departure_dt", "airline", "flight_code", "fare_class", "price_pkr", "scrape_ts"]
    return rows.sample(n=min(10, len(rows)), random_state=RANDOM_SEED)[columns].to_string(index=False)
