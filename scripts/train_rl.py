"""Train and evaluate the optional v2 pricing agent on simulated demand."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.rl.evaluate import REPORT_PATH, train_and_evaluate
from src.pricing.rl.policy import POLICY_LABELS


if __name__ == "__main__":
    try:
        results = train_and_evaluate()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
    for result in results.values():
        served = "q_learning" if result["eligible"] else result["best_serving_baseline"]
        print(f"{result['simulation_scenario_label']} · {result['heldout_episodes']:,} Simulated runs per sensitivity · Advisory {POLICY_LABELS[served]}.")
        for variant in result["variants"]:
            print(f"  {variant['label']} · Winner {POLICY_LABELS[variant['winner']]} · Q-learning gap PKR {variant['lift_pkr']:+,.0f}.")
    print(f"See {REPORT_PATH}.")
