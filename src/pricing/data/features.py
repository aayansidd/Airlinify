"""Normalize identifiers and derive time features for listed fares."""

import re
from datetime import datetime

import pandas as pd

from src.predict import PAKISTAN_TIME
from src.pricing.data.loads import LOAD_COLUMNS, coerce_load_types, parse_load

LONG_COLUMNS = [
    "scrape_ts", "origin", "destination", "airline", "flight_code", "flight_id",
    "departure_dt", "fare_class", "tier_name", "price_pkr", "days_to_departure",
    "is_domestic_direct", *LOAD_COLUMNS,
]
OBSERVATION_KEY = ["scrape_ts", "flight_id", "fare_class", "tier_name"]


def airline_key(name: str) -> str:
    """Return a case- and punctuation-insensitive key for an airline name."""
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def canonical_airline(name: str, domestic_airlines: list[str]) -> str:
    """Normalize known carrier aliases and preserve other public carrier names."""
    known = {airline_key(airline): airline for airline in domestic_airlines}
    known.update({
        "pakistaninternationalairlines": "PIA", "pegasus": "Pegasus Airlines",
        "srilankan": "SriLankan Airlines", "qatarairways": "Qatar Airways",
        "gulfair": "Gulf Air", "emirates": "Emirates", "flydubai": "flydubai",
        "flynas": "flynas", "saudia": "Saudia", "pegasusairlines": "Pegasus Airlines",
        "srilankanairlines": "SriLankan Airlines",
    })
    return known.get(airline_key(name), " ".join(name.split()))


def canonical_fare_class(value: object) -> str:
    """Convert baggage labels to nil, whole kilograms, or unknown."""
    if pd.isna(value) or not str(value).strip():
        return "unknown"
    label = str(value).strip().casefold()
    if label in {"nil", "nil baggage", "no baggage", "0", "0kg", "0 kg"}:
        return "nil"
    kilograms = re.fullmatch(r"(\d+)(?:\.0+)?\s*(?:kg)?", label)
    if kilograms:
        return f"{int(kilograms[1])}kg"
    return "unknown"


def pakistan_datetime(value: str | datetime) -> datetime:
    """Return an ISO timestamp in Pakistan local time without a UTC offset."""
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    return parsed.astimezone(PAKISTAN_TIME).replace(tzinfo=None) if parsed.tzinfo else parsed


def flight_identity(departure: datetime, flight_code: str) -> str:
    """Identify one dated flight, distinguishing different departure times."""
    return f"{departure.date()}_{departure:%H:%M:%S}_{flight_code.strip().upper()}"


def normalize_fares(raw: pd.DataFrame, domestic_airlines: list[str]) -> tuple[pd.DataFrame, int]:
    """Canonicalize source values and discard observations after departure."""
    fares = raw.copy()
    for column in ("origin", "destination", "flight_code"):
        fares[column] = fares[column].str.strip().str.upper()
    if not fares["origin"].str.fullmatch("[A-Z]{3}").all() or not fares["destination"].str.fullmatch("[A-Z]{3}").all():
        raise ValueError("Origin and destination must be three-letter airport codes")
    fares["airline"] = fares["airline"].map(lambda name: canonical_airline(name, domestic_airlines))
    if fares["airline"].eq("").any() or fares["flight_code"].eq("").any():
        raise ValueError("Airline and flight code are required")
    fares["tier_name"] = fares["tier_name"].fillna("").str.strip()
    fares["fare_class"] = fares["fare_class"].map(canonical_fare_class)
    for column in ("departure_dt", "scrape_ts"):
        fares[column] = pd.to_datetime(fares[column].map(pakistan_datetime))
    late = fares["scrape_ts"] > fares["departure_dt"]
    fares = fares.loc[~late].copy()
    loads, extras = [], []
    for row in fares.to_dict("records"):
        timestamp = row["scrape_ts"]
        raw_timestamp = row.get("load_asof_ts")
        if pd.notna(raw_timestamp) and str(raw_timestamp).strip():
            try:
                timestamp = pakistan_datetime(raw_timestamp)
            except (ValueError, TypeError):
                timestamp = None
        load = parse_load(row, timestamp) if timestamp is not None and timestamp <= row["departure_dt"] else None
        if load and load.load_source != "scraper" and timestamp != row["scrape_ts"]:
            extra = {**row, **load.record(), "scrape_ts": timestamp, "price_pkr": None, "scraper_seats_left": None,
                     "fare_class": "unknown", "tier_name": "__flight_load__"}
            extras.append(extra)
            load = parse_load({"seats_left": row.get("seats_left")}, row["scrape_ts"])
        loads.append(load.record() if load else {})
    for column in LOAD_COLUMNS:
        fares[column] = [load.get(column) for load in loads]
    coerce_load_types(fares)
    fares["price_pkr"] = pd.to_numeric(fares["price_pkr"], errors="coerce").astype(float)
    if extras:
        separate = pd.DataFrame(extras)[fares.columns]
        coerce_load_types(separate)
        separate["price_pkr"] = float("nan")
        fares = pd.concat([fares, separate], ignore_index=True)
    fares["flight_id"] = fares["departure_dt"].dt.strftime("%Y-%m-%d_%H:%M:%S_") + fares["flight_code"]
    fares["days_to_departure"] = (fares["departure_dt"] - fares["scrape_ts"]).dt.total_seconds() / 86_400
    fares["is_domestic_direct"] = fares["airline"].isin(domestic_airlines)
    return fares[LONG_COLUMNS], int(late.sum())
