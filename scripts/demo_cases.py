"""Compute the three demo flights through the real API, using a throwaway audit database."""

import json
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from src.pricing.api.main import create_app

OUTPUT = Path("docs/demo_cases.json")
DEMO_DATE = "2027-01-10"
ROUTE = {"origin": "ISB", "destination": "KHI", "airline": "PIA", "fare_class": "nil"}
# Held-out PIA flights (baseline scenario). Each is verified against its rule below, so a data change cannot slip through.
DEMO_FLIGHTS = {
    "A": ("PK-369", "2027-01-10T16:30:00", "Behind pace and above market: expect a decrease"),
    "B": ("PK-301", "2027-01-10T10:00:00", "Ahead of pace and below market: expect an increase"),
    "C": ("PK-309", "2027-01-10T19:00:00", "On pace: expect a hold"),
}


def request_body(code: str, departure: str) -> dict:
    """Build the POST /recommend body for one demo flight."""
    return {**ROUTE, "flight_code": code, "departure_dt": departure}


def check(case: str, row: dict) -> None:
    """Fail loudly if a flight no longer fits its demo role."""
    rules = {
        "A": row["pace"] == "behind" and row["price_index"] > 1 and row["action"] == "decrease",
        "B": row["pace"] == "ahead" and row["price_index"] < 1 and row["action"] == "increase",
        "C": row["pace"] == "on_pace" and row["action"] == "hold",
    }
    if not rules[case]:
        raise SystemExit(f"Demo flight {case} no longer fits its role: {row}")


def compute_cases() -> list[dict]:
    """Call /recommend for the three flights against a fresh, empty audit database."""
    with tempfile.TemporaryDirectory() as directory:
        app = create_app(audit_path=Path(directory) / "audit.sqlite3")
        rows = []
        with TestClient(app) as client:
            for case, (code, departure, role) in DEMO_FLIGHTS.items():
                response = client.post("/recommend", json=request_body(code, departure))
                response.raise_for_status()
                advice = response.json()
                seat = advice["seat_factor"]
                row = {
                    "case": case, "role": role, "flight_id": advice["flight_id"], "flight_code": code, "departure_dt": departure,
                    "fare_class": "nil", "current_price": advice["current_price"], "recommended_price": advice["recommended_price"],
                    "action": advice["action"], "change_pct": advice["change_pct"], "seat_factor": round(seat["value"], 4),
                    "expected_seat_factor": round(seat["expected_at_this_point"], 4), "pace": seat["pace"],
                    "price_index": round(advice["price_index"], 4), "flag": advice["flag"],
                    "market_median": advice["competitor_snapshot"]["median"], "floor": advice["guardrails"]["floor"],
                    "ceiling": advice["guardrails"]["ceiling"], "policy_used": advice["policy_used"],
                    "reason": advice["seat_factor_explanation"], "recommendation_id": advice["recommendation_id"],
                    "seat_factor_source": seat["source"], "is_simulated": seat["is_simulated"],
                }
                check(case, row)
                rows.append(row)
    return rows


def main() -> None:
    rows = compute_cases()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for row in rows:
        print(f"{row['case']}  {row['flight_id']}  PKR {row['current_price']:,.0f} -> {row['recommended_price']:,}  "
              f"{row['action']} {row['change_pct']:+.2f}%  seat factor {row['seat_factor']:.1%} vs {row['expected_seat_factor']:.1%} ({row['pace']})")
    print(f"Saved {OUTPUT}.")


if __name__ == "__main__":
    main()
