"""Convert ISB–KHI fare tracker workbooks to a long-format CSV."""

import argparse
import re
from collections import Counter
from contextlib import closing
from datetime import date, datetime, time
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterable, Iterator

import pandas as pd
from filelock import FileLock
from openpyxl import load_workbook

from src.features import departure_features

SHEET_NAME = "Sastaticket Data"
METADATA_HEADERS = ("Date", "Departure", "Airline", "Flight Code", "Tier Name", "Baggage")
DOMESTIC_CARRIERS = {"airblue", "airsial", "flyjinnah", "pia", "sereneair", "southair"}
FOREIGN_CARRIERS = {
    "emirates", "flydubai", "flynas", "gulfair", "pegasusairlines",
    "qatarairways", "saudia", "srilankanairlines",
}
MISSING_PRICES = {"", "-", "–", "—", "n/a", "scrapper failed", "scraper failed"}
PRICE_PATTERN = re.compile(r"(?:PKR\s*)?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?", re.I)
ROUTE_PATTERN = re.compile(r"Route:\s*([A-Z]{3})\s*(?:➔|→|->)\s*([A-Z]{3})\b", re.I)
DTYPES = {
    "origin": "string",
    "destination": "string",
    "airline": "string",
    "flight_code": "string",
    "flight_id": "string",
    "fare_tier_name": "string",
    "baggage_tier": "string",
    "market": "string",
    "departure_datetime": "string",
    "snapshot_datetime": "string",
    "snapshot_id": "string",
    "days_to_departure": "int64",
    "hours_to_departure": "float64",
    "day_of_week": "int64",
    "hour_of_day": "int64",
    "is_weekend": "bool",
    "price_pkr": "Float64",
}
OBSERVATION_KEY = [
    "origin", "destination", "flight_id", "airline",
    "fare_tier_name", "baggage_tier", "snapshot_id",
]


def parse_price(value: object) -> int | float | None:
    """Parse a PKR fare cell and return None for recognized missing values."""
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if isfinite(value) and value >= 0:
            return value
    if isinstance(value, str):
        if value.strip().casefold() in MISSING_PRICES:
            return None
        match = PRICE_PATTERN.fullmatch(value.strip())
        if match:
            whole, fraction = match.groups()
            whole = whole.replace(",", "")
            return float(whole + fraction) if fraction else int(whole)
    raise ValueError(f"Unrecognized PKR fare {value!r}")


def _resolve_departure_date(value: object, anchor: date) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    label = str(value).strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", label):
        return date.fromisoformat(label)
    month_day = datetime.strptime(f"{label}-2000", "%d-%b-%Y")
    candidates = []
    for year in (anchor.year - 1, anchor.year, anchor.year + 1):
        try:
            candidates.append(date(year, month_day.month, month_day.day))
        except ValueError:
            continue
    if not candidates:
        raise ValueError(f"Could not resolve departure date {label!r} around {anchor}")
    return min(candidates, key=lambda candidate: abs(candidate - anchor))


def fill_departure_dates(values: Iterable[object], anchor: date) -> Iterator[date]:
    """Fill merged date gaps using the first snapshot and prior dates to infer years."""
    current = None
    for value in values:
        if value is not None and str(value).strip():
            current = _resolve_departure_date(value, current or anchor)
        if current is None:
            raise ValueError("The first fare row is missing its departure date")
        yield current


def _market(airline: str) -> str:
    name = "".join(airline.casefold().split())
    if name in DOMESTIC_CARRIERS:
        return "domestic"
    if name in FOREIGN_CARRIERS:
        return "foreign"
    return "unknown"


def _baggage_tier(value: object) -> str | None:
    if value is None or not str(value).strip():
        return None
    label = str(value).strip().casefold()
    if label == "nil baggage":
        return "0kg"
    match = re.fullmatch(r"(\d+)\s*kg", label)
    if match:
        return f"{int(match[1])}kg"
    raise ValueError(f"Unrecognized baggage allowance {value!r}")


def _snapshot_columns(headers: tuple) -> dict[int, datetime]:
    snapshots = {}
    for index, header in enumerate(headers):
        if header is None or header in METADATA_HEADERS or header == "DCS LOAD":
            continue
        try:
            snapshots[index] = (
                header if isinstance(header, datetime)
                else datetime.strptime(str(header).strip(), "%I:%M:%S%p %m/%d/%Y")
            )
        except ValueError as error:
            raise ValueError(f"Unrecognized snapshot header {header!r}") from error
    if not snapshots:
        raise ValueError("No timestamped snapshot columns found")
    return snapshots


def _read_workbook(path: Path, counts: Counter) -> Iterator[dict]:
    with closing(load_workbook(path, read_only=True, data_only=True)) as book:
        if SHEET_NAME not in book:
            raise ValueError(f"Missing worksheet {SHEET_NAME!r}")
        headers, *rows = book[SHEET_NAME].values

    missing = set(METADATA_HEADERS).difference(headers)
    if missing:
        raise ValueError(f"Missing headers {', '.join(sorted(missing))}")
    date_col, time_col, airline_col, code_col, tier_col, bag_col = (
        headers.index(header) for header in METADATA_HEADERS
    )
    snapshots = _snapshot_columns(headers)
    anchor = min(snapshots.values()).date()
    fare_rows = []
    route = None
    for row_number, row in enumerate(rows, start=2):
        if not any(value is not None for value in row):
            continue
        footer = ROUTE_PATTERN.match(str(row[date_col]).strip())
        if footer:
            route = tuple(code.upper() for code in footer.groups())
            continue
        fare_rows.append((row_number, row))
    if route is None:
        raise ValueError("Missing route footer with origin and destination codes")
    origin, destination = route
    counts["fare_rows"] = len(fare_rows)
    counts["snapshots"] = len(snapshots)
    dates = fill_departure_dates((row[date_col] for _, row in fare_rows), anchor)
    for row_number, row in fare_rows:
        try:
            departure_date = next(dates)
            departure_time = row[time_col]
            if not isinstance(departure_time, time):
                departure_time = datetime.strptime(str(departure_time).strip(), "%I:%M %p").time()
            departure = datetime.combine(departure_date, departure_time)
            airline = str(row[airline_col] or "").strip()
            flight_code = str(row[code_col] or "").strip().upper()
            if not airline or not flight_code:
                raise ValueError("Missing airline or flight code")
            fare_tier = str(row[tier_col] or "").strip()
            identity = {
                "origin": origin,
                "destination": destination,
                "airline": airline,
                "flight_code": flight_code,
                "flight_id": f"{departure.isoformat()}|{flight_code}",
                "fare_tier_name": fare_tier or None,
                "baggage_tier": _baggage_tier(row[bag_col]),
                "market": _market(airline),
                "departure_datetime": departure.isoformat(),
            }
            for column, snapshot in snapshots.items():
                price = parse_price(row[column])
                if snapshot > departure:
                    counts["post_departure"] += 1
                    counts["priced_post_departure"] += int(price is not None)
                    continue
                yield {
                    **identity,
                    "snapshot_datetime": snapshot.isoformat(),
                    "snapshot_id": snapshot.isoformat(),
                    **departure_features(departure, snapshot),
                    "price_pkr": price,
                }
        except ValueError as error:
            raise ValueError(f"Row {row_number}: {error}") from error


def _merge_observations(existing: pd.DataFrame, incoming: pd.DataFrame) -> tuple[pd.DataFrame, int]:
    combined = pd.concat([existing, incoming], ignore_index=True)
    duplicates = combined.duplicated(OBSERVATION_KEY, keep=False)
    if not duplicates.any():
        return combined, 0

    repeated = combined.loc[duplicates]
    price_counts = repeated.groupby(OBSERVATION_KEY, dropna=False)["price_pkr"].nunique()
    conflicts = price_counts[price_counts > 1]
    if not conflicts.empty:
        raise ValueError(f"Conflicting listed prices for observation {conflicts.index[0]}")

    # Prefer a priced copy within the new batch, and leave existing rows intact.
    prices = repeated.groupby(OBSERVATION_KEY, dropna=False)["price_pkr"].transform("max")
    archived = repeated.index < len(existing)
    newly_priced = repeated["price_pkr"].isna() & prices.notna()
    to_fill = repeated.index[newly_priced & ~archived]
    combined.loc[to_fill, "price_pkr"] = prices.loc[to_fill]
    archived_gaps = int((newly_priced & archived).sum())
    return combined.drop_duplicates(OBSERVATION_KEY).reset_index(drop=True), archived_gaps


def _save_csv(frame: pd.DataFrame, output: Path) -> None:
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=output.parent, delete=False) as temp:
            temp_path = Path(temp.name)
            frame.to_csv(temp, index=False)
        temp_path.replace(output)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _print_summary(frame: pd.DataFrame) -> None:
    missing_share = frame.isna().mean()
    print("\nMissing share by column")
    print(missing_share.map("{:.2%}".format).to_string())
    print("\nListed price distribution by market (PKR)")
    prices = frame.groupby("market")["price_pkr"]
    distribution = prices.agg(rows="size", priced="count", min="min", median="median", max="max")
    print(distribution.to_string())
    print(f"Duplicate observation keys in output {frame.duplicated(OBSERVATION_KEY).sum():,}")


def main() -> None:
    """Clean the raw workbooks, save the accumulated CSV, and report data quality."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--output", type=Path, default=Path("data/processed/fares.csv"))
    args = parser.parse_args()
    files = sorted(path for path in args.raw_dir.glob("*.xlsx") if not path.name.startswith("~$"))
    if not files:
        parser.error(f"No .xlsx workbooks found in {args.raw_dir}")

    records = []
    for path in files:
        counts = Counter()
        try:
            records.extend(_read_workbook(path, counts))
        except ValueError as error:
            parser.error(f"{path.name}: {error}")
        total = counts["fare_rows"] * counts["snapshots"]
        print(
            f"{path.name} | {counts['fare_rows']:,} fare options x {counts['snapshots']} snapshots "
            f"= {total:,} cells; dropped {counts['post_departure']:,} after departure "
            f"({counts['priced_post_departure']:,} with prices)"
        )

    incoming = pd.DataFrame.from_records(records, columns=list(DTYPES)).astype(DTYPES)
    if incoming.empty:
        parser.error("The input workbooks produced no observations at or before departure")
    incoming_duplicates = int(incoming.duplicated(OBSERVATION_KEY).sum())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(f"{args.output}.lock"):
        existing = incoming.iloc[:0]
        if args.output.exists():
            existing = pd.read_csv(args.output, dtype=DTYPES, keep_default_na=False, na_values=[""])
        try:
            frame, archived_gaps = _merge_observations(existing, incoming)
        except ValueError as error:
            parser.error(str(error))
        if not frame.equals(existing):
            _save_csv(frame, args.output)

    print(f"Incoming observations {len(incoming):,}, including {incoming_duplicates:,} repeated keys")
    print(f"Saved dataset {args.output} | {len(frame):,} observations, {len(frame) - len(existing):,} new")
    if archived_gaps:
        print(f"Existing missing prices preserved for {archived_gaps:,} keys with a priced incoming copy")
    _print_summary(frame)


if __name__ == "__main__":
    main()
