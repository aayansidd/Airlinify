"""Verify additive SQLite migration and guarded, atomic bulk decisions."""

import sqlite3
from contextlib import closing

import pytest

from src.pricing.audit.log import bulk_accept, initialize, list_decisions, record_recommendation


def test_old_rows_survive_additive_migration_and_bulk_review_is_atomic(tmp_path):
    path = tmp_path / "audit.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
            CREATE TABLE recommendations (id TEXT PRIMARY KEY, created_at TEXT, flight TEXT, advice TEXT);
            CREATE TABLE decisions (id INTEGER PRIMARY KEY, recommendation_id TEXT, decided_at TEXT, analyst TEXT,
                                    decision TEXT, final_price INTEGER, note TEXT);
            INSERT INTO recommendations VALUES ('old', 'yesterday', '{"airline":"PIA"}', '{}');
            INSERT INTO decisions VALUES (1, 'old', 'yesterday', 'Prior analyst', 'rejected', NULL, 'Keep record');
        """)
    initialize(path)
    initialize(path)
    previous = list_decisions(path, "PIA")[0]
    assert (previous["id"], previous["analyst"], previous["note"], previous["reason"]) == (1, "Prior analyst", "Keep record", None)
    bounds = {"floor": 20_000, "ceiling": 40_000}
    hold = record_recommendation(path, {"airline": "PIA"}, {
        "action": "hold", "change_pct": 0, "current_price": 30_000, "recommended_price": 30_000, "guardrails": bounds,
    })
    large = record_recommendation(path, {"airline": "PIA"}, {
        "action": "increase", "change_pct": 8, "current_price": 30_000, "recommended_price": 32_400, "guardrails": bounds,
    })
    with pytest.raises(ValueError, match="at most"):
        bulk_accept(path, "PIA", [hold, large], "Analyst", 3)
    assert list_decisions(path, "PIA") == [previous]
    saved = bulk_accept(path, "PIA", [hold], "Analyst", 3)
    assert saved[0]["final_price"] == 30_000
    with pytest.raises(ValueError, match="pending"):
        bulk_accept(path, "PIA", [hold], "Analyst", 3)
    with pytest.raises(ValueError, match="pending"):
        bulk_accept(path, "PIA", [large, hold], "Analyst", None)
    accepted = bulk_accept(path, "PIA", [large], "Analyst", None)
    assert accepted[0]["final_price"] == 32_400
