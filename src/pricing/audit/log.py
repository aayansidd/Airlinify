"""Persist advisory recommendations and analyst decisions in SQLite."""

import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

AUDIT_PATH = Path("data/processed/pricing_audit.sqlite3")


def initialize(path: Path) -> None:
    """Create the audit tables if the deployment is new."""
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
        """)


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


def record_decision(
    path: Path, client_airline: str, recommendation_id: str, analyst: str, decision: str,
    final_price: int | None, note: str | None,
) -> dict:
    """Validate the decision against saved advice and append its audit record."""
    with closing(sqlite3.connect(path)) as db, db:
        row = db.execute("SELECT flight, advice FROM recommendations WHERE id = ?", (recommendation_id,)).fetchone()
        if row is None or json.loads(row[0])["airline"] != client_airline:
            raise LookupError("Recommendation was not found. Refresh the recommendations and try again.")
        advice = json.loads(row[1])
        if decision == "accepted":
            if final_price is not None and final_price != advice["recommended_price"]:
                raise ValueError("Use edited to accept a different price.")
            final_price = advice["recommended_price"]
        elif decision == "edited":
            if final_price is None:
                raise ValueError("An edited decision requires final_price.")
            bounds = advice["guardrails"]
            if not bounds["floor"] <= final_price <= bounds["ceiling"]:
                raise ValueError(f"An edited price must be between PKR {bounds['floor']:,} and {bounds['ceiling']:,}.")
        elif final_price is not None:
            raise ValueError("A rejected recommendation has no final price.")
        timestamp = datetime.now(UTC).isoformat()
        cursor = db.execute(
            "INSERT INTO decisions (recommendation_id, decided_at, analyst, decision, final_price, note) VALUES (?, ?, ?, ?, ?, ?)",
            (recommendation_id, timestamp, analyst, decision, final_price, note),
        )
        identity = cursor.lastrowid
    return {
        "id": identity, "recommendation_id": recommendation_id, "decided_at": timestamp,
        "analyst": analyst, "decision": decision, "final_price": final_price, "note": note,
    }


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
