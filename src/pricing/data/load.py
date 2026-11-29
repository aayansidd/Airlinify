"""Read the legacy workbooks and daily scraper CSVs into a shared raw shape."""

from collections import Counter
from pathlib import Path

import pandas as pd

from src.clean import _read_workbook, parse_price

LEGACY_FILES = ("MASTER_FARES_TRACKER_ISB_KHI.xlsx", "3 times.xlsx", "3_times.xlsx")
RAW_COLUMNS = [
    "scrape_ts", "origin", "destination", "airline", "flight_code",
    "departure_dt", "fare_class", "tier_name", "price_pkr",
]
CSV_REQUIRED = {"scrape_ts", "origin", "destination", "airline", "flight_code", "departure_dt", "price"}


def load_sources(raw_dir: Path) -> tuple[pd.DataFrame, list[dict]]:
    """Read approved workbooks and every daily CSV under scrapes/."""
    frames = []
    sources = []
    for filename in LEGACY_FILES:
        path = raw_dir / filename
        if not path.is_file():
            continue
        counts = Counter()
        wide_records = list(_read_workbook(path, counts))
        frame = pd.DataFrame.from_records(wide_records).rename(
            columns={
                "snapshot_datetime": "scrape_ts", "departure_datetime": "departure_dt",
                "baggage_tier": "fare_class", "fare_tier_name": "tier_name",
            }
        ).reindex(columns=RAW_COLUMNS)
        frames.append(frame)
        sources.append({
            "file": filename, "rows": counts["fare_rows"] * counts["snapshots"],
            "after_departure": counts["post_departure"],
        })
    for path in sorted((raw_dir / "scrapes").glob("*.csv")):
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        missing = CSV_REQUIRED - set(frame)
        if missing:
            raise ValueError(f"{path.name} is missing columns {', '.join(sorted(missing))}")
        if "currency" in frame and not frame["currency"].str.strip().str.upper().isin(("", "PKR")).all():
            raise ValueError(f"{path.name} contains non-PKR prices")
        price = frame["price"]
        if "status" in frame:
            price = price.where(~frame["status"].str.strip().str.lower().isin(("not_listed", "error")), "")
        frame["price_pkr"] = price.map(parse_price)
        frame = frame.rename(columns={"baggage": "fare_class"}).reindex(columns=RAW_COLUMNS)
        frames.append(frame)
        sources.append({"file": f"scrapes/{path.name}", "rows": len(frame), "after_departure": 0})
    if not frames:
        raise ValueError(f"No approved workbooks or scraper CSVs found in {raw_dir}")
    return pd.concat(frames, ignore_index=True), sources
