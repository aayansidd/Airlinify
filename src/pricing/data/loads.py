"""Normalize DCS observations and retain scraper inventory hints separately."""

import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

REAL_SOURCES = ("dcs", "manual")
# Display names for each load source. Every screen and report uses these, so a reading is never mislabelled.
SOURCE_LABELS = {"dcs": "DCS", "manual": "Manual", "scraper": "Scraper hint", "simulated": "Simulated"}
LOAD_COLUMNS = ["seats_sold", "capacity", "seat_factor", "load_source", "load_asof_ts", "scraper_seats_left"]
RAW_LOAD_COLUMNS = ["dcs_load", "seats_sold", "capacity", "seat_factor", "load_source", "load_asof_ts", "seats_left"]
MISSING = {"", "-", "–", "—", "skipped", "n/a", "na", "none", "nan", "<na>"}


def coerce_load_types(frame: pd.DataFrame) -> None:
    """Keep optional numeric, label and timestamp fields consistent across intake files."""
    frame["load_source"] = frame["load_source"].fillna("")
    frame["load_asof_ts"] = pd.to_datetime(frame["load_asof_ts"], errors="coerce", format="mixed")
    for column in ("seats_sold", "capacity", "seat_factor", "scraper_seats_left"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype(float)


def number(value: object) -> float | None:
    """Read finite numeric strings and percentages, including spreadsheet cells."""
    text = str(value).strip().casefold().replace(",", "")
    if text in MISSING:
        return None
    try:
        x = float(text.rstrip("%")) / (100 if text.endswith("%") else 1)
    except ValueError:
        return None
    return x if math.isfinite(x) else None


def whole(value: object, minimum: int = 0) -> int | None:
    """Accept whole nonnegative seats and keep zero distinct from missing."""
    x = number(value)
    return int(x) if x is not None and x.is_integer() and x >= minimum else None


@dataclass(frozen=True)
class LoadObservation:
    """A flight-wide load reading and its observation time in Pakistan local time."""

    seats_sold: int | None
    capacity: int | None
    seat_factor: float | None
    load_source: str
    load_asof_ts: datetime
    scraper_seats_left: int | None = None
    simulation_scenario: str | None = None

    def record(self) -> dict:
        """Return the row representation used in the normalized archive."""
        return asdict(self)


def parse_load(row: dict, timestamp: datetime) -> LoadObservation | None:
    """Parse separate fields or a DCS count, ratio or percentage from a source row."""
    hint = whole(row.get("seats_left"))
    source = str(row.get("load_source", "")).strip().casefold()
    tag = str(row.get("dcs_load", "")).strip().casefold()
    sold = whole(row.get("seats_sold"))
    capacity = whole(row.get("capacity"), 1)
    factor = number(row.get("seat_factor"))
    pair = re.fullmatch(r"([\d,]+)\s*/\s*([\d,]+)", tag)
    if pair:
        sold, capacity = whole(pair[1]), whole(pair[2], 1)
    elif tag.endswith("%") or (number(tag) is not None and 0 < number(tag) < 1):
        factor = number(tag)
    elif sold is None:
        sold = whole(tag)
    if sold is not None and capacity is not None:
        if sold > capacity:
            sold, factor = None, None
        else:
            factor = sold / capacity
    if factor is not None and not 0 <= factor <= 1:
        factor = None
    if source != "scraper" and (sold is not None or factor is not None):
        return LoadObservation(sold, capacity, factor, "manual" if source == "manual" else "dcs", timestamp, hint)
    return LoadObservation(None, None, None, "scraper", timestamp, hint) if hint is not None else None


def load_rows(frame: pd.DataFrame, *, before: datetime | None = None) -> list[LoadObservation]:
    """Return distinct timestamped archive readings for one flight."""
    subset = frame.loc[frame["load_asof_ts"].notna() & frame["load_source"].ne("")]
    if before is not None:
        subset = subset.loc[subset["load_asof_ts"].le(before)]
    return [
        LoadObservation(whole(sold), whole(capacity, 1), number(factor), source, ts.to_pydatetime(), whole(hint))
        for sold, capacity, factor, source, ts, hint in subset[LOAD_COLUMNS].drop_duplicates().itertuples(index=False, name=None)
    ]
