"""Train and evaluate the optional v2 pricing agent on simulated demand."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.rl.evaluate import REPORT_PATH, train_and_evaluate
from src.pricing.rl.policy import POLICY_LABELS


if __name__ == "__main__":
    try:
        result = train_and_evaluate()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from error
    served = "q_learning" if result["eligible"] else result["best_serving_baseline"]
    print(f"{result['heldout_episodes']:,} held-out Simulated episodes per sensitivity. Advisory policy: {POLICY_LABELS[served]}.")
    for variant in result["variants"]:
        print(f"{variant['label']}: Q-learning vs {POLICY_LABELS[variant['best_baseline']]} PKR {variant['lift_pkr']:+,.0f} Simulated mean revenue.")
    print(f"See {REPORT_PATH}.")
