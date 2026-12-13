"""Re-run the baseline policy study at lower assumed demand levels, in memory only.

The served study, config/config.yaml and the Q-tables are never modified. For each level the
booking arrival rate after the first quote (simulator.daily_arrival_rate) is scaled, then the same
seeded training, multiplier tuning and held-out evaluation as scripts/train_rl.py are repeated.
The 1.0x run must reproduce the stored study exactly, otherwise the script stops.
Output: models/v2/demand_sensitivity.json. All results are Simulated.
"""

import json
import sys
import warnings
from datetime import date
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np

from src.pricing.config import load_config
from src.pricing.data.clean import LONG_PATH, _write_text, data_summary, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.recommend.seat_factor import demand_profile
from src.pricing.rl import evaluate as ev
from src.pricing.rl.policy import STUDY_PATH
from src.pricing.rl.qlearn import train_q_table
from src.pricing.sim.evaluate import eligible_quotes

OUTPUT = Path("models/v2/demand_sensitivity.json")
REPORT = Path("reports/seat_factor_variation.md")
START, END = "<!-- demand-sensitivity:start -->", "<!-- demand-sensitivity:end -->"
LABELS = {"seat_factor": "Seat factor", "time_based": "Time-based", "market_index": "Index to median", "match_lowest": "Match lowest",
          "keep_current": "Keep current", "random": "Random control", "q_learning": "Q-learning", "fixed_multiplier": "Flat multiplier (tuned)"}
SENTENCE = ("The ranking depends on the assumed demand level; at the configured level nearly every flight sells out, "
            "so the policy that charges the most wins; only real load data can choose the right level.")
LEVELS = (("Configured demand", 1.0), ("Half the arrival rate", 0.5), ("Quarter of the arrival rate", 0.25))
SCENARIO = "baseline"


def run_level(config, factor: float, fares, model, quotes, partitions) -> dict:
    """Repeat the seeded study steps for one demand level and return the configured-sensitivity results."""
    base_rate = config.simulator["daily_arrival_rate"]
    scaled = config.model_copy(update={"simulator": {**config.simulator, "daily_arrival_rate": base_rate * factor}})
    sim = demand_profile(scaled)
    train, tune, held = partitions
    openings, _ = ev.evaluation_openings(quotes, scaled, sim, fares, SCENARIO)
    train_seed, action_seed, tuning_seed, test_seed = np.random.SeedSequence(sim.seed).spawn(4)
    table = train_q_table(ev._training_episodes(train, scaled, sim, train_seed, openings), scaled.rl, np.random.default_rng(action_seed))
    multiplier = ev._tune_multiplier(tune, scaled, sim, tuning_seed, openings)
    variant = ev._evaluate(held, scaled, sim, test_seed, table, multiplier, openings)[0]
    policies = sorted(variant["policies"], key=lambda row: -row["mean_revenue"])
    return {
        "arrival_rate_factor": factor, "daily_arrival_rate": base_rate * factor, "tuned_multiplier": multiplier,
        "winner": policies[0]["policy"], "ranking": [row["policy"] for row in policies],
        "seat_factor_rank": [row["policy"] for row in policies].index("seat_factor") + 1,
        "policies": {row["policy"]: {key: row[key] for key in ("mean_revenue", "se_revenue", "mean_load_factor")} for row in policies},
    }


def report_section(result: dict) -> str:
    """Markdown table of mean Simulated revenue per policy at each demand level (baseline scenario)."""
    levels = result["levels"]
    lines = [START, "## Demand-level sensitivity (Simulated, baseline scenario)", "",
             f"Same held-out flights, seeds and {result['heldout_episodes']:,} episodes per level; only `{result['parameter']}` is scaled. "
             "Mean Simulated revenue in PKR millions, with mean load factor in brackets.", "",
             "| Policy | " + " | ".join(f"{level['label']} (x{level['arrival_rate_factor']:g})" for level in levels) + " |",
             "| --- |" + " ---: |" * len(levels)]
    for policy in levels[0]["ranking"]:
        cells = [f"{level['policies'][policy]['mean_revenue'] / 1e6:.3f} ({level['policies'][policy]['mean_load_factor']:.0%})" for level in levels]
        lines.append(f"| {LABELS[policy]} | " + " | ".join(cells) + " |")
    lines += ["| **Winner** | " + " | ".join(f"**{LABELS[level['winner']]}**" for level in levels) + " |",
              "| Seat factor rank (of 8) | " + " | ".join(str(level["seat_factor_rank"]) for level in levels) + " |", "",
              SENTENCE, ""]
    uncertainty = Path("models/v2/policy_uncertainty.json")
    if uncertainty.exists():
        base = json.loads(uncertainty.read_text(encoding="utf-8"))["scenarios"]["baseline"]
        tie = base["hindsight_vs_seat_factor"]
        lines += [f"At the configured level a flat {base['hindsight_multiplier']:.2f}x price chosen in hindsight on the held-out flights earns "
                  f"PKR {base['hindsight_mean_revenue']:,.0f}, a statistical tie with seat factor (difference {tie['mean_diff']:+,.0f}, "
                  f"95% interval {tie['ci95'][0]:,.0f} to {tie['ci95'][1]:,.0f}). It uses held-out information, so it is a bound, not a competitor.", ""]
    lines += [END]
    return "\n".join(lines)


def write_report_section(result: dict) -> None:
    """Replace (or append) the marked section in the policy report, leaving the rest untouched."""
    text = REPORT.read_text(encoding="utf-8") if REPORT.exists() else ""
    if START in text and END in text:
        text = text[:text.index(START)].rstrip() + "\n\n" + text[text.index(END) + len(END):].lstrip()
    _write_text(REPORT, text.rstrip() + "\n\n" + report_section(result) + "\n")


def main() -> None:
    config = load_config()
    fares = read_fares()
    model = joblib.load(MODEL_PATH)
    metadata = model["metadata"]
    quotes = eligible_quotes(fares, model, config)
    partitions = ev.split_quotes(quotes, date.fromisoformat(metadata["split"]["departure_cutoff"]))
    stored = json.loads(STUDY_PATH.read_text(encoding="utf-8"))
    levels = []
    for label, factor in LEVELS:
        print(f"{label} (x{factor}) ...", flush=True)
        level = {"label": label, **run_level(config, factor, fares, model, quotes, partitions)}
        print(f"  winner {level['winner']}, seat factor rank {level['seat_factor_rank']}", flush=True)
        levels.append(level)
    reference = {row["policy"]: row["mean_revenue"] for row in stored["variants"][0]["policies"]}
    drift = max(abs(levels[0]["policies"][policy]["mean_revenue"] - value) for policy, value in reference.items())
    if drift > 1e-6:
        raise SystemExit(f"The x1.0 run differs from the stored study by PKR {drift:.6f}. Rebuild the study first.")
    result = {"is_simulated": True, "scenario": SCENARIO, "model_version": metadata["model_version"],
              "data_hash": data_summary(fares, LONG_PATH)["data_hash"], "heldout_episodes": stored["heldout_episodes"],
              "parameter": "simulator.daily_arrival_rate", "levels": levels}
    _write_text(OUTPUT, json.dumps(result, indent=2))
    write_report_section(result)
    print(f"x1.0 run matches the stored study. Saved {OUTPUT} and updated {REPORT}.")


if __name__ == "__main__":
    main()
