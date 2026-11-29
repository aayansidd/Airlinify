"""Re-evaluate the four PIA pricing rules in the simulator."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.sim.evaluate import REPORT_PATH, evaluate_simulator


if __name__ == "__main__":
    result = evaluate_simulator()
    print(f"{result['scenarios']:,} simulated scenarios across {result['flight_count']} flights. Report {REPORT_PATH}.")
    for variant in result["variants"]:
        print(f"{variant['label']}: {variant['winner']}")
