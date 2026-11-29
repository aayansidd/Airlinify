"""Keep manual load entries and stable fallback openings in the local audit database."""

import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from src.pricing.data.loads import LoadObservation


def saved_loads(path: Path, route: str | None = None, flight_id: str | None = None) -> list[dict]:
    """Read append-only records newest first, including analyst attribution."""
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='flight_loads'").fetchone() is None:
            return []
        if route is None:
            return [dict(row) for row in db.execute("SELECT * FROM flight_loads WHERE source='manual' ORDER BY id DESC")]
        return [dict(row) for row in db.execute(
            "SELECT * FROM flight_loads WHERE route=? AND flight_id=? ORDER BY load_asof_ts DESC, id DESC", (route, flight_id),
        )]


def as_observation(row: dict) -> LoadObservation:
    """Convert one database entry to the shared load representation."""
    return LoadObservation(row["seats_sold"], row["capacity"], row["seat_factor"], row["source"], datetime.fromisoformat(row["load_asof_ts"]))


def manual_load_version(path: Path) -> int:
    """Return a cache revision that changes when a new manual reading is recorded."""
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT COALESCE(MAX(id), 0) FROM flight_loads WHERE source='manual'").fetchone()[0]


def save_load(path: Path, route: str, flight_id: str, load: LoadObservation, analyst: str | None = None, note: str | None = None) -> dict:
    """Append a manual reading or atomically keep the first Simulated estimate."""
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        cursor = db.execute(
            """INSERT INTO flight_loads (route, flight_id, load_asof_ts, created_at, source, seats_sold, capacity, seat_factor, analyst, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (route, flight_id) WHERE source='simulated' DO NOTHING""",
            (route, flight_id, load.load_asof_ts.isoformat(), datetime.now(UTC).isoformat(), load.load_source,
             load.seats_sold, load.capacity, load.seat_factor, analyst, note),
        )
        if load.load_source == "simulated":
            row = db.execute("SELECT * FROM flight_loads WHERE route=? AND flight_id=? AND source='simulated'", (route, flight_id)).fetchone()
        else:
            row = db.execute("SELECT * FROM flight_loads WHERE id=?", (cursor.lastrowid,)).fetchone()
        return dict(row)
