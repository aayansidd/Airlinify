"""Demo safety: a leftover manual reading for a demo flight is caught, and a reset clears it."""

import sys
from datetime import datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
ARTIFACTS = [ROOT / "data/processed/fares_long.csv", ROOT / "models/v2/fare_model.joblib"]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in ARTIFACTS), reason="run scripts\\setup_and_run.bat first")


def test_manual_reading_on_demo_flight_fails_loudly_and_reset_restores(tmp_path, monkeypatch):
    import reset_demo
    from demo_cases import compute_cases
    from src.pricing.audit.loads import save_load
    from src.pricing.data.loads import LoadObservation

    monkeypatch.chdir(ROOT)
    demo_db = tmp_path / "demo.sqlite3"
    reset_demo.reset(demo_db)
    assert [row["change_pct"] for row in compute_cases(demo_db)] == [-4.0, 10.62, 0.0]
    save_load(demo_db, "ISB-KHI", "2027-01-10_16:30:00_PK-369", LoadObservation(60, 150, 0.4, "manual", datetime(2026, 12, 13, 20)), "rehearsal", None)
    with pytest.raises(SystemExit, match="Demo flight A"):
        compute_cases(demo_db)
    reset_demo.reset(demo_db)
    assert [row["change_pct"] for row in compute_cases(demo_db)] == [-4.0, 10.62, 0.0]


def test_reset_refuses_the_real_audit_log():
    import reset_demo
    from src.pricing.audit.log import AUDIT_PATH

    with pytest.raises(SystemExit, match="Refusing"):
        reset_demo.reset(AUDIT_PATH)
