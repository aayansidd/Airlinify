"""Terminal demo for the video: one success and two failures, readable at 1080p. Run it against demo mode."""

import argparse
import json
import sys
import textwrap
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo_cases import DEMO_FLIGHTS, request_body

API = "http://127.0.0.1:8010"
WIDTH = 64


def heading(text: str) -> None:
    print("\n" + "=" * WIDTH + f"\n{text}\n" + "=" * WIDTH)


def money(value: float) -> str:
    return f"PKR {value:,.0f}"


def show_request(method: str, path: str, body: dict | None = None) -> None:
    print(f"> {method} {path}")
    if body:
        for key, value in body.items():
            print(f">   {key}: {value}")


def seat_line(seat: dict) -> str:
    """Describe a seat-factor reading with its true source (DCS, Manual, Scraper hint or Simulated)."""
    return f"{seat['value']:.1%} vs {seat['expected_at_this_point']:.1%} expected ({seat['source_label']})"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-real", action="store_true", help="Run even if the API is not using the demo database.")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        info = httpx.get(f"{API}/data-info", timeout=10).json()
    except httpx.HTTPError:
        print("The API is not running. Start it with scripts\\start_demo.bat.")
        return 1
    if not info.get("demo_mode") and not args.allow_real:
        print("The API is using the REAL audit database. Stop it and run scripts\\start_demo.bat,")
        print("or pass --allow-real if you really want to write to the real log.")
        return 1
    heading("AIRLINIFY  |  API demo (all demand figures are Simulated)")
    print(f"Fare model   : {info['model_version']}")
    print(f"Pricing rule : {info['policy_version']}")
    print(f"Archive      : {info['rows']:,} rows, {info['scrape_days']} scrape days")

    code, departure, _ = DEMO_FLIGHTS["A"]
    body = request_body(code, departure)
    heading("1. SUCCESS: recommend a price for flight A")
    show_request("POST", "/recommend", body)
    response = httpx.post(f"{API}/recommend", json=body, timeout=30)
    advice = response.json()
    seat = advice["seat_factor"]
    print(f"< HTTP {response.status_code} OK")
    print(f"  Flight        {advice['flight_id']}")
    print(f"  Current       {money(advice['current_price'])}")
    print(f"  Recommended   {money(advice['recommended_price'])}  ({advice['action']}, {advice['change_pct']:+.2f}%)")
    print(f"  Guardrails    {money(advice['guardrails']['floor'])} to {money(advice['guardrails']['ceiling'])}")
    print(f"  Rule used     {advice['policy_used']}")
    print(f"  Seat factor   {seat_line(seat)}")
    print(f"  Pace          {seat['pace']}")
    print("  Why:")
    for line in textwrap.wrap(advice["seat_factor_explanation"], 58):
        print(f"    {line}")

    ceiling = advice["guardrails"]["ceiling"]
    heading("2. BLOCKED: an edit above the price ceiling")
    decision = {"recommendation_id": advice["recommendation_id"], "analyst": "demo", "decision": "edited",
                "final_price": ceiling + 5000, "note": "Trying a price above the ceiling"}
    show_request("POST", "/decisions", {"decision": "edited", "final_price": decision["final_price"]})
    blocked = httpx.post(f"{API}/decisions", json=decision, timeout=30)
    print(f"< HTTP {blocked.status_code} (rejected, nothing was saved)")
    print(f"  {blocked.json()['detail']}")
    print("  The analyst must choose a price inside the guardrails.")

    heading("3. NO DATA: a date that was never scraped")
    path = "/market-prices?origin=ISB&destination=KHI&date=2027-03-01"
    show_request("GET", path)
    empty = httpx.get(API + path, timeout=30)
    print(f"< HTTP {empty.status_code} (not found)")
    print(f"  {empty.json()['detail']}")
    print("  A missing price is never treated as zero or sold out.")
    print("\nDone. These failures are expected behaviour, not crashes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
