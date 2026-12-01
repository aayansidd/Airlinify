"""Discover and read route workbooks and scraper CSVs."""

from contextlib import closing
from datetime import datetime, time
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from src.clean import METADATA_HEADERS, ROUTE_PATTERN, fill_departure_dates, parse_price
from src.pricing.data.features import LONG_COLUMNS, normalize_fares, pakistan_datetime
from src.pricing.data.loads import RAW_LOAD_COLUMNS

RAW_COLUMNS = [
    "scrape_ts", "origin", "destination", "airline", "flight_code",
    "departure_dt", "fare_class", "tier_name", "price_pkr", *RAW_LOAD_COLUMNS,
]
CSV_REQUIRED = {"scrape_ts", "origin", "destination", "airline", "flight_code", "departure_dt"}
INTAKE_SUFFIXES = {".xlsx", ".csv"}


def _intake_files(raw_dir: Path) -> list[Path]:
    return sorted(p for folder in (raw_dir, raw_dir / "scrapes") for p in folder.glob("*") if p.is_file())


def raw_file_inventory(raw_dir: Path) -> dict[str, list[int]]:
    """Fingerprint workbook and scraper inputs without reading their contents."""
    inventory = {}
    for path in _intake_files(raw_dir):
        if path.suffix.lower() not in INTAKE_SUFFIXES or path.name.startswith("~$"):
            continue
        try:
            stat = path.stat()
        except FileNotFoundError:
            continue
        inventory[path.relative_to(raw_dir).as_posix()] = [stat.st_mtime_ns, stat.st_size]
    return inventory


def _timestamp(header: object) -> datetime | None:
    if isinstance(header, datetime):
        return header
    if not isinstance(header, str):
        return None
    label = header.strip().replace(" AM ", "AM ").replace(" PM ", "PM ")
    for parser in (lambda value: datetime.strptime(value, "%I:%M:%S%p %m/%d/%Y"), datetime.fromisoformat):
        try:
            return pakistan_datetime(parser(label))
        except ValueError:
            continue
    return None


def _routes(rows: list[tuple]) -> set[tuple[str, str]]:
    return {
        tuple(value.upper() for value in match.groups())
        for row in rows for cell in row if isinstance(cell, str)
        if (match := ROUTE_PATTERN.match(cell.strip()))
    }


def _workbook(path: Path) -> list[tuple[str, list[tuple]]]:
    with closing(load_workbook(path, read_only=True, data_only=True)) as book:
        return [(sheet.title, list(sheet.values)) for sheet in book.worksheets]


def _sheet(rows: list[tuple], shared_routes: set[tuple[str, str]]) -> pd.DataFrame:
    metadata = set(METADATA_HEADERS)
    location = next((i for i, row in enumerate(rows) if metadata.issubset(row)), None)
    if location is None:
        raise ValueError("missing fare headers")
    headers = rows[location]
    snapshots = {i: timestamp for i, cell in enumerate(headers) if (timestamp := _timestamp(cell)) is not None}
    if not snapshots:
        raise ValueError("no timestamped snapshot columns")
    routes = _routes(rows) or shared_routes
    if len(routes) != 1:
        raise ValueError("missing or ambiguous route footer")
    origin, destination = next(iter(routes))
    date_column, departure_column, airline_column, code_column, tier_column, baggage_column = (
        headers.index(name) for name in METADATA_HEADERS
    )
    entries = [row for row in rows[location + 1:] if row[airline_column] and row[code_column]]
    load_columns = {str(label).strip().lower().replace(" ", "_"): i for i, label in enumerate(headers)}
    dates = fill_departure_dates((row[date_column] for row in entries), min(snapshots.values()).date())
    records = []
    for row, departure_date in zip(entries, dates, strict=True):
        departure_time = row[departure_column]
        if isinstance(departure_time, datetime):
            departure_time = departure_time.time()
        elif not isinstance(departure_time, time):
            departure_time = pd.to_datetime(str(departure_time), format="%I:%M %p").time()
        departure = datetime.combine(departure_date, departure_time)
        load_at = max((snapshot for snapshot in snapshots.values() if snapshot <= departure), default=None)
        records.extend([
            timestamp, origin, destination, str(row[airline_column]), str(row[code_column]), departure,
            row[baggage_column], row[tier_column], parse_price(row[column]),
            *(row[load_columns[name]] if name in load_columns and timestamp == load_at else None for name in RAW_LOAD_COLUMNS),
        ] for column, timestamp in snapshots.items())
    return pd.DataFrame(records, columns=RAW_COLUMNS)


def _csv(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    frame = frame.rename(columns={name: name.strip().lower().replace(" ", "_") for name in frame
                                  if name.strip().lower().replace(" ", "_") in RAW_LOAD_COLUMNS})
    price_column = "price" if "price" in frame else "price_pkr"
    missing = (CSV_REQUIRED | {price_column}) - set(frame)
    if missing:
        raise ValueError(f"missing columns {', '.join(sorted(missing))}")
    if "currency" in frame and not frame["currency"].str.strip().str.upper().isin(("", "PKR")).all():
        raise ValueError("contains non-PKR prices")
    price = frame[price_column]
    if "status" in frame:
        listed = ~frame["status"].str.strip().str.lower().isin(("not_listed", "error"))
        price = price.where(listed, "")
        if "seats_left" in frame:
            frame["seats_left"] = frame["seats_left"].where(listed, "")
    frame["price_pkr"] = price.map(parse_price)
    if "fare_class" not in frame:
        frame = frame.rename(columns={"baggage": "fare_class"})
    return frame.reindex(columns=RAW_COLUMNS)


def load_sources(raw_dir: Path, domestic_airlines: list[str]) -> tuple[pd.DataFrame, list[dict]]:
    """Read both intake folders and account for every file or workbook sheet."""
    frames = []
    sources = []

    def record(name: str, raw: pd.DataFrame) -> None:
        if raw.empty:
            raise ValueError("no fare rows")
        fares, late = normalize_fares(raw, domestic_airlines)
        frames.append(fares)
        sources.append({"file": name, "rows": len(raw), "after_departure": late, "status": "Read"})

    for path in _intake_files(raw_dir):
        name = path.relative_to(raw_dir).as_posix()
        if path.name.startswith("~$"):
            sources.append({"file": name, "status": "Skipped", "reason": "temporary Office file"})
            continue
        if path.suffix.lower() not in INTAKE_SUFFIXES:
            sources.append({"file": name, "status": "Skipped", "reason": "unsupported file type"})
            continue
        try:
            if path.suffix.lower() == ".csv":
                record(name, _csv(path))
                continue
            sheets = _workbook(path)
            shared_routes = set().union(*(_routes(rows) for _, rows in sheets))
            for title, rows in sheets:
                label = f"{name} / {title}"
                try:
                    record(label, _sheet(rows, shared_routes))
                except (ValueError, TypeError, AttributeError) as error:
                    sources.append({"file": label, "status": "Skipped", "reason": str(error)})
        except (OSError, ValueError, TypeError, AttributeError, BadZipFile, InvalidFileException) as error:
            sources.append({"file": name, "status": "Skipped", "reason": str(error)})
    return (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=LONG_COLUMNS)), sources
