"""Build every artifact the app needs from the committed raw data, rebuilding only what is out of date."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.pricing.config import load_config
from src.pricing.data.clean import LONG_PATH, data_summary, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.rl.policy import STUDY_PATH, active_study, scenario_path
from src.pricing.sim.evaluate import POLICY_PATH, active_evaluation
from src.pricing.sim.scenarios import SCENARIO_LABELS


def run(step: str, script: str) -> None:
    """Run one project script and stop the bootstrap if it fails."""
    print(f"\n=== {step} ===", flush=True)
    result = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=ROOT)
    if result.returncode:
        raise SystemExit(f"{step} failed (exit {result.returncode}).")


def current_model() -> dict | None:
    """Return the saved fare model if it was trained on the present archive."""
    import joblib

    try:
        model = joblib.load(MODEL_PATH)
        digest = data_summary(read_fares(LONG_PATH), LONG_PATH)["data_hash"]
    except (OSError, ValueError, AttributeError, KeyError, ImportError, EOFError):
        return None
    return model if model["metadata"].get("data_hash") == digest else None


def current_extra(path: Path, model: dict, digest: str) -> bool:
    """Check that a derived study was built from the current fare model and archive."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return saved.get("model_version") == model["metadata"]["model_version"] and saved.get("data_hash") == digest


def main() -> None:
    run("1/6 Load and clean the raw fare data", "run_pipeline.py")
    model = current_model()
    if model is None:
        run("2/6 Train the fare model", "train_fare.py")
        model = current_model()
    else:
        print("\n=== 2/6 Fare model is current, skipping ===")
    config = load_config()
    digest = data_summary(read_fares(LONG_PATH), LONG_PATH)["data_hash"]
    if active_evaluation(POLICY_PATH, config, model, digest) is None:
        run("3/6 Evaluate the pricing rules in the simulator", "evaluate_simulator.py")
    else:
        print("\n=== 3/6 Rule evaluation is current, skipping ===")
    if all(active_study(scenario_path(STUDY_PATH, scenario), config, model, digest, scenario) for scenario in SCENARIO_LABELS):
        print("\n=== 4/6 Policy study is current, skipping ===")
        rebuilt = False
    else:
        run("4/6 Build the policy study (rules and Q-learning)", "train_rl.py")
        rebuilt = True
    for step, script, output in (("5/6 Paired uncertainty replay", "policy_uncertainty.py", "models/v2/policy_uncertainty.json"),
                                 ("6/6 Demand-level sensitivity", "demand_sensitivity.py", "models/v2/demand_sensitivity.json")):
        if rebuilt or not current_extra(ROOT / output, model, digest):
            run(step, script)
        else:
            print(f"\n=== {step} is current, skipping ===")
    print("\nBootstrap finished. Artifacts are current.", flush=True)


if __name__ == "__main__":
    main()
