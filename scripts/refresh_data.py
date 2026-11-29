"""Reload intake files and optionally refresh the fare model."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.data.clean import QUALITY_PATH, run_pipeline


def main() -> None:
    """Refresh the local fare archive and show the outcome."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retrain", action="store_true", help="Also train a model on the refreshed archive.")
    args = parser.parse_args()
    try:
        info = run_pipeline().attrs["refresh"]
        print(f"{info['new_rows']:,} new rows; {info['rows']:,} total; {info['scrape_days']} scrape days.")
        print(f"{info['enriched_load_rows']:,} existing rows supplemented with load data.")
        print(f"Departures {info['departure_start']} to {info['departure_end']}. Routes {', '.join(info['routes'])}.")
        if info["scrape_days"] > 1:
            print("Multiple scrape days: the time signal is no longer single-day, and evaluation also holds out later scrapes.")
        else:
            print("One scrape day: days_to_departure is confounded with departure date.")
        for source in info["sources"]:
            print(f"{source['status']} {source['file']}" + (f" ({source['reason']})" if source.get("reason") else ""))
        print(f"Data quality report {QUALITY_PATH}.")
        if args.retrain:
            from src.pricing.models.fare_model import train_fare_model

            model = train_fare_model()
            print(f"Trained {model['model_version']}.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
