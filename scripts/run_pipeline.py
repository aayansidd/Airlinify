"""Run the v2 ingestion pipeline and print prices for manual spot checks."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.data.clean import LONG_PATH, QUALITY_PATH, run_pipeline, spot_check


if __name__ == "__main__":
    fares = run_pipeline()
    print(f"Saved {len(fares):,} observations to {LONG_PATH}. Quality report at {QUALITY_PATH}.")
    print("\nPublic listings for manual spot checks\n")
    print(spot_check(fares))
