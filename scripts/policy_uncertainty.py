"""Replay the held-out policy study to measure uncertainty. Reads the study, changes nothing in it.

Writes models/v2/policy_uncertainty.json with, per demand scenario:
 - paired seat-factor vs time-based differences (episode level and flight level),
 - the hindsight best flat multiplier on the held-out flights (diagnostic only, it uses held-out data),
 - Q-learning coverage diagnostics (how often the greedy policy sees a state it never learned).
All numbers are Simulated.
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
from scipy import stats

from src.pricing.config import load_config
from src.pricing.data.clean import LONG_PATH, _write_text, data_summary, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.recommend.seat_factor import demand_profile
from src.pricing.rl import evaluate as ev
from src.pricing.rl.policy import COMPARISON_POLICIES, Q_TABLE_PATH, STUDY_PATH, scenario_path
from src.pricing.rl.qlearn import greedy_action
from src.pricing.sim.env import PRICE_CHANGES, PricingEnv
from src.pricing.sim.evaluate import eligible_quotes, sensitivity_variants

OUTPUT = Path("models/v2/policy_uncertainty.json")
SCENARIOS = ("baseline", "stress_test")


def _se(values: np.ndarray) -> float:
    return float(values.std(ddof=1) / np.sqrt(len(values)))


def _paired(a: np.ndarray, b: np.ndarray, flights: np.ndarray) -> dict:
    diff = a - b
    by_flight = np.array([diff[flights == flight].mean() for flight in sorted(set(flights))])
    t_value = float(stats.t.ppf(0.975, len(by_flight) - 1))
    return {
        "mean_diff": float(diff.mean()), "se_diff": _se(diff),
        "ci95": [float(diff.mean() - 1.96 * _se(diff)), float(diff.mean() + 1.96 * _se(diff))],
        "episodes_won": float((diff > 0).mean()), "flights": int(len(by_flight)),
        "flights_won": int((by_flight > 0).sum()), "flight_level_se": _se(by_flight),
        "flight_level_ci95": [float(by_flight.mean() - t_value * _se(by_flight)), float(by_flight.mean() + t_value * _se(by_flight))],
    }


def analyse(scenario: str, config, sim, fares, model, quotes, partitions) -> dict:
    train, tune, held = partitions
    study = json.loads(scenario_path(STUDY_PATH, scenario).read_text(encoding="utf-8"))
    table = np.load(scenario_path(Q_TABLE_PATH, scenario))
    openings, _ = ev.evaluation_openings(quotes, config, sim, fares, scenario)
    multiplier = study["fixed_multiplier"]
    _, _, _, test_seed = np.random.SeedSequence(sim.seed).spawn(4)
    market_seed, control_seed = test_seed.spawn(2)
    control = np.random.default_rng(control_seed)
    configured = sensitivity_variants(sim)[0][1]
    revenue = {policy: [] for policy in COMPARISON_POLICIES}
    grid = {m: [] for m in ev.MULTIPLIERS}
    flights, actions_taken = [], []
    for quote, draws in ev.scenario_batches(held, config.rl.heldout_episodes, config, sim, market_seed, openings):
        random_actions = control.integers(len(PRICE_CHANGES), size=draws.reference.shape)
        for i, actions in enumerate(random_actions):
            env = PricingEnv(quote, draws, i, sim.price_sensitivity * configured,
                             opening_seats=openings[(quote.route, quote.identity)].seats_sold, seat_settings=config.seat_factor)
            for policy in COMPARISON_POLICIES:
                revenue[policy].append(ev._episode_result(env, policy, config, multiplier, table, actions)[0])
            for m in ev.MULTIPLIERS:
                grid[m].append(ev._episode_result(env, "fixed_multiplier", config, m, table, actions)[0])
            flights.append(quote.identity)
            state, _ = env.reset()
            while state is not None:
                action = greedy_action(table, state)
                actions_taken.append(action)
                state, *_ = env.step(action)
    revenue = {policy: np.asarray(values) for policy, values in revenue.items()}
    grid = {m: np.asarray(values) for m, values in grid.items()}
    flights = np.asarray(flights)
    stored = {row["policy"]: row["mean_revenue"] for row in study["variants"][0]["policies"]}
    drift = max(abs(revenue[p].mean() - stored[p]) for p in stored)
    best = max(grid, key=lambda m: grid[m].mean())
    # How often does the greedy policy act in a state whose Q row is all zero (never learned)?
    unseen = total = 0
    for quote, draws in ev.scenario_batches(held, 200, config, sim, np.random.SeedSequence(1), openings):
        for i in range(len(draws.reference)):
            env = PricingEnv(quote, draws, i, sim.price_sensitivity, opening_seats=openings[(quote.route, quote.identity)].seats_sold,
                             seat_settings=config.seat_factor)
            state, _ = env.reset()
            while state is not None:
                total += 1
                unseen += int(not table[state].any())
                state, *_ = env.step(greedy_action(table, state))
    shares = np.bincount(actions_taken, minlength=len(PRICE_CHANGES)) / len(actions_taken)
    lead = lambda items: [round(min(q.days for q in items), 1), round(float(np.median([q.days for q in items])), 1), round(max(q.days for q in items), 1)]
    return {
        "episodes": int(len(flights)), "flights": int(len(set(flights))), "replay_max_abs_drift_vs_study_pkr": float(drift),
        "seat_factor_vs_time_based": _paired(revenue["seat_factor"], revenue["time_based"], flights),
        "seat_factor_vs_market_index": _paired(revenue["seat_factor"], revenue["market_index"], flights),
        "q_learning_vs_random": _paired(revenue["q_learning"], revenue["random"], flights),
        "q_learning_vs_keep_current": _paired(revenue["q_learning"], revenue["keep_current"], flights),
        "tuned_multiplier": multiplier, "tuned_multiplier_mean_revenue": float(grid[multiplier].mean()),
        "hindsight_multiplier": float(best), "hindsight_mean_revenue": float(grid[best].mean()),
        "hindsight_se": _se(grid[best]),
        "hindsight_vs_seat_factor": _paired(grid[best], revenue["seat_factor"], flights),
        "multiplier_grid_mean_revenue": {f"{m:.2f}": float(v.mean()) for m, v in grid.items()},
        "q_learning": {
            "nonzero_q_entries": int(np.count_nonzero(table)), "q_entries": int(table.size),
            "greedy_action_share": {f"{PRICE_CHANGES[k]:+.0%}": float(shares[k]) for k in range(len(PRICE_CHANGES))},
            "heldout_decisions_in_unlearned_states": float(unseen / total), "sampled_decisions": int(total),
            "lead_days_min_median_max": {"train": lead(train), "tune": lead(tune), "heldout": lead(held)},
        },
    }


def main() -> None:
    config = load_config()
    sim = demand_profile(config)
    fares = read_fares()
    model = joblib.load(MODEL_PATH)
    metadata = model["metadata"]
    quotes = eligible_quotes(fares, model, config)
    partitions = ev.split_quotes(quotes, date.fromisoformat(metadata["split"]["departure_cutoff"]))
    result = {"is_simulated": True, "model_version": metadata["model_version"], "data_hash": data_summary(fares, LONG_PATH)["data_hash"],
              "scenarios": {}}
    for scenario in SCENARIOS:
        print(f"Replaying {scenario} ...", flush=True)
        result["scenarios"][scenario] = analyse(scenario, config, sim, fares, model, quotes, partitions)
        print(f"  replay drift vs study: PKR {result['scenarios'][scenario]['replay_max_abs_drift_vs_study_pkr']:.6f}", flush=True)
    _write_text(OUTPUT, json.dumps(result, indent=2))
    print(f"Saved {OUTPUT}.")


if __name__ == "__main__":
    main()
