"""Persist advisory recommendations and analyst decisions in SQLite."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

AUDIT_PATH = Path("data/processed/pricing_audit.sqlite3")
REJECT_REASONS = ("Market moved", "Competitor promo", "Strategic fare", "Inventory concern", "Other")


def initialize(path: Path) -> None:
    """Create or extend the audit tables without rewriting historical rows."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS recommendations (
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                flight TEXT NOT NULL, advice TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS decisions (
                id INTEGER PRIMARY KEY, recommendation_id TEXT NOT NULL REFERENCES recommendations(id),
                decided_at TEXT NOT NULL, analyst TEXT NOT NULL, decision TEXT NOT NULL,
                final_price INTEGER, note TEXT
            );
            CREATE TABLE IF NOT EXISTS flight_loads (
                id INTEGER PRIMARY KEY, route TEXT NOT NULL, flight_id TEXT NOT NULL,
                load_asof_ts TEXT NOT NULL, created_at TEXT NOT NULL, source TEXT NOT NULL,
                seats_sold INTEGER, capacity INTEGER, seat_factor REAL,
                analyst TEXT, note TEXT
            );
            CREATE INDEX IF NOT EXISTS flight_load_history ON flight_loads (route, flight_id, load_asof_ts, id);
            CREATE UNIQUE INDEX IF NOT EXISTS one_simulated_opening ON flight_loads (route, flight_id) WHERE source = 'simulated';
            CREATE TABLE IF NOT EXISTS scenario_openings (
                route TEXT NOT NULL, flight_id TEXT NOT NULL, scenario TEXT NOT NULL, profile TEXT NOT NULL,
                load_asof_ts TEXT NOT NULL, seats_sold INTEGER NOT NULL, capacity INTEGER NOT NULL,
                PRIMARY KEY (route, flight_id, scenario, profile)
            );
        """)
        with db:
            db.execute("BEGIN IMMEDIATE")
            columns = {row[1] for row in db.execute("PRAGMA table_info(decisions)")}
            if "reason" not in columns:
                db.execute("ALTER TABLE decisions ADD COLUMN reason TEXT")
            if "supersedes_id" not in columns:
                db.execute("ALTER TABLE decisions ADD COLUMN supersedes_id INTEGER REFERENCES decisions(id)")
            db.execute("CREATE INDEX IF NOT EXISTS decisions_by_recommendation ON decisions (recommendation_id, id)")


def record_recommendation(path: Path, flight: dict, advice: dict) -> str:
    """Store a distinct recommendation once and return its stable ID."""
    serialized_flight = json.dumps(flight, sort_keys=True, default=str)
    serialized_advice = json.dumps(advice, sort_keys=True)
    identity = hashlib.sha256(f"{serialized_flight}\n{serialized_advice}".encode()).hexdigest()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute(
            "INSERT OR IGNORE INTO recommendations VALUES (?, ?, ?, ?)",
            (identity, datetime.now(UTC).isoformat(), serialized_flight, serialized_advice),
        )
    return identity


def _append_decision(
    db: sqlite3.Connection, client_airline: str, recommendation_id: str, analyst: str, decision: str,
    final_price: int | None, note: str | None, reason: str | None, bulk_threshold: float | None = None,
    bulk: bool = False,
) -> dict:
    row = db.execute("SELECT flight, advice FROM recommendations WHERE id = ?", (recommendation_id,)).fetchone()
    if row is None or json.loads(row[0])["airline"] != client_airline:
        raise LookupError("Recommendation was not found. Refresh the recommendations and try again.")
    advice = json.loads(row[1])
    previous = db.execute(
        "SELECT id, decision FROM decisions WHERE recommendation_id = ? ORDER BY id DESC LIMIT 1", (recommendation_id,)
    ).fetchone()
    bounds = advice["guardrails"]
    if (bulk or bulk_threshold is not None) and previous and previous[1] != "pending":
        raise ValueError("Bulk review is limited to pending recommendations. Refresh the review list.")
    if bulk_threshold is not None:
        difference = 100 * abs(advice["recommended_price"] - advice["current_price"])
        if advice["action"] != "hold" and difference > bulk_threshold * advice["current_price"]:
            raise ValueError(f"Bulk review is limited to holds or changes of at most {bulk_threshold:g}%.")
    if decision == "accepted":
        if final_price is not None and final_price != advice["recommended_price"]:
            raise ValueError("Use edited to accept a different price.")
        final_price = advice["recommended_price"]
    elif decision == "edited" and final_price is None:
        raise ValueError("An override requires a final price.")
    elif decision in ("rejected", "pending") and final_price is not None:
        raise ValueError("Declined and pending recommendations have no final price.")
    if final_price is not None and not bounds["floor"] <= final_price <= bounds["ceiling"]:
        raise ValueError(f"Final price must be between PKR {bounds['floor']:,} and PKR {bounds['ceiling']:,}.")
    if decision == "rejected" and reason not in REJECT_REASONS:
        raise ValueError("Choose a reason before declining.")
    if decision != "rejected" and reason is not None:
        raise ValueError("Decline reasons only apply to rejected recommendations.")
    if decision == "pending" and (previous is None or previous[1] == "pending"):
        raise ValueError("There is no active decision to undo.")
    timestamp = datetime.now(UTC).isoformat()
    supersedes = previous[0] if previous else None
    cursor = db.execute(
        """INSERT INTO decisions (recommendation_id, decided_at, analyst, decision, final_price, note, reason, supersedes_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (recommendation_id, timestamp, analyst, decision, final_price, note, reason, supersedes),
    )
    return {
        "id": cursor.lastrowid, "recommendation_id": recommendation_id, "decided_at": timestamp,
        "analyst": analyst, "decision": decision, "final_price": final_price,
        "note": note, "reason": reason, "supersedes_id": supersedes,
    }


def record_decision(
    path: Path, client_airline: str, recommendation_id: str, analyst: str, decision: str,
    final_price: int | None, note: str | None, reason: str | None = None,
) -> dict:
    """Validate and append a decision while keeping the superseded record."""
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return _append_decision(db, client_airline, recommendation_id, analyst, decision, final_price, note, reason)


def bulk_accept(
    path: Path, client_airline: str, identities: list[str], analyst: str, threshold: float | None,
) -> list[dict]:
    """Apply pending prices atomically, or roll back the batch.

    A threshold limits the batch to holds and small changes. Without one, every pending
    recommendation is accepted at its guardrailed price.
    """
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return [
            _append_decision(db, client_airline, identity, analyst, "accepted", None, None, None, threshold, bulk=True)
            for identity in identities
        ]


def list_decisions(path: Path, client_airline: str) -> list[dict]:
    """Return only the configured client's decisions and their original recommendations."""
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT decisions.*, recommendations.flight, recommendations.advice
            FROM decisions JOIN recommendations ON recommendations.id = decisions.recommendation_id
            ORDER BY decisions.id DESC
        """).fetchall()
    output = []
    for row in rows:
        flight = json.loads(row["flight"])
        if flight["airline"] == client_airline:
            output.append({**dict(row), "flight": flight, "advice": json.loads(row["advice"])})
    return output
