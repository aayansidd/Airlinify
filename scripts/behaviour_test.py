"""Print the pricing behaviour grid using one observed client market context."""

import sys
from pathlib import Path

import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.config import load_config
from src.pricing.data.clean import _write_text, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.recommend.behaviour import behaviour_grid, compact_grid

REPORT = Path("reports/recommendation_behaviour.md")


def main() -> None:
    """Write and print the same test matrix shown in the dashboard."""
    result = behaviour_grid(read_fares(), joblib.load(MODEL_PATH), load_config())
    table = compact_grid(result)
    context = (f"Observed market context {result['client_airline']} {result['flight_id']} on {result['route']}. "
               f"Median PKR {result['market_median']:,.0f}. Limits PKR {result['floor']:,.0f} to {result['ceiling']:,.0f}. "
               "Below and above market start at 90% and 110% of the median, rounded to PKR.")
    _write_text(REPORT, "\n".join([
        "# Recommendation behaviour", "", context, "", result["reading"], "",
        "| " + " | ".join(table.columns) + " |", "|" + " --- |" * len(table.columns),
        *("| " + " | ".join(map(str, row)) + " |" for row in table.itertuples(index=False, name=None)), "",
    ]))
    print(context)
    print(table.to_string(index=False))
    print(f"{len(result['cases'])} cases. Report {REPORT}.")


if __name__ == "__main__":
    main()
