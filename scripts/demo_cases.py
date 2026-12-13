"""Compute the three demo flights through the real API, using a throwaway audit database."""

import argparse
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
# The demo must reproduce these advisory changes exactly (percent, rounded to 2 dp). See docs/NUMBERS.md.
EXPECTED_CHANGE_PCT = {"A": -4.00, "B": 10.62, "C": 0.00}
TOLERANCE_PCT = 0.01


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
    if abs(row["change_pct"] - EXPECTED_CHANGE_PCT[case]) > TOLERANCE_PCT:
        raise SystemExit(f"Demo flight {case} changed: expected {EXPECTED_CHANGE_PCT[case]:+.2f}%, got {row['change_pct']:+.2f}%. "
                         "Reset the demo database (scripts\\reset_demo.bat) and remove manual loads for the demo flights.")


def compute_cases(audit_path: Path | None = None) -> list[dict]:
    """Call /recommend for the three flights, against a fresh temporary audit database by default.

    Pass audit_path to verify the database the demo will actually use (for example the demo database).
    """
    with tempfile.TemporaryDirectory() as directory:
        app = create_app(audit_path=audit_path or Path(directory) / "audit.sqlite3")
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit-path", type=Path, help="Verify against this audit database instead of a temporary one.")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    rows = compute_cases(args.audit_path)
    if args.audit_path is None:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    for row in rows:
        print(f"{row['case']}  {row['flight_id']}  PKR {row['current_price']:,.0f} -> {row['recommended_price']:,}  "
              f"{row['action']} {row['change_pct']:+.2f}%  seat factor {row['seat_factor']:.1%} vs {row['expected_seat_factor']:.1%} ({row['pace']})")
    print("All three demo flights reproduce." + ("" if args.audit_path else f" Saved {OUTPUT}."))


if __name__ == "__main__":
    main()
