"""Draw the README figures into reports/figures/ with large fonts for slides and video.

Figures: pipeline diagram, fare-model MAE comparison, policy revenue with 95% error bars (baseline
scenario), the recommendation-behaviour heatmap, and the demand-level sensitivity. Reads only the
current artifacts, so the figures always match docs/NUMBERS.md.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyBboxPatch

from src.pricing.config import load_config
from src.pricing.data.clean import read_fares
from src.pricing.models.fare_model import BASELINE_NAME, MODEL_PATH, SIMPLE_BASELINE_NAME
from src.pricing.recommend.behaviour import DAYS, FACTORS, POSITIONS, behaviour_grid

OUT = ROOT / "reports" / "figures"
LABELS = {"seat_factor": "Seat factor", "time_based": "Time-based", "market_index": "Index to median", "match_lowest": "Match lowest",
          "keep_current": "Keep current", "random": "Random control", "q_learning": "Q-learning", "fixed_multiplier": "Flat multiplier, tuned"}
GREEN, BLUE, GREY, RED = "#187c6a", "#3b6e8f", "#9aa5b1", "#b5523b"
plt.rcParams.update({"font.size": 18, "axes.titlesize": 22, "axes.labelsize": 19, "xtick.labelsize": 17, "ytick.labelsize": 17,
                     "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 100})


def save(figure, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    figure.savefig(OUT / name, dpi=120, bbox_inches="tight", metadata={"Software": None})
    plt.close(figure)
    print(f"Wrote reports/figures/{name}")


def pipeline() -> None:
    figure, axis = plt.subplots(figsize=(16, 6.2))
    axis.set_axis_off()
    axis.set_xlim(0, 16)
    axis.set_ylim(0, 6.2)
    boxes = [
        (0.2, 3.4, "Public fares\n3 Sastaticket\nworkbooks", GREY), (3.3, 3.4, "Load + clean\nlong fare\ntable", BLUE),
        (6.4, 3.4, "Fare model\nmedian vs\nLightGBM", BLUE), (9.5, 3.4, "Pricing rule\nseat factor +\nguardrails", GREEN),
        (12.6, 3.4, "FastAPI +\nStreamlit\ndashboard", BLUE), (9.5, 0.4, "Simulator\npolicy study\nQ-learning", GREY),
        (12.6, 0.4, "Analyst\ndecides\n+ audit log", GREEN),
    ]
    for x, y, text, colour in boxes:
        axis.add_patch(FancyBboxPatch((x, y), 2.9, 2.2, boxstyle="round,pad=0.08", facecolor=colour, edgecolor="none", alpha=0.95))
        axis.text(x + 1.45, y + 1.1, text, ha="center", va="center", color="white", fontsize=16, fontweight="bold", linespacing=1.3)
    arrow = {"arrowstyle": "-|>", "color": "#33475b", "lw": 2.5, "mutation_scale": 26}
    for start, end in (((3.1, 4.5), (3.3, 4.5)), ((6.2, 4.5), (6.4, 4.5)), ((9.3, 4.5), (9.5, 4.5)), ((12.4, 4.5), (12.6, 4.5)),
                       ((10.95, 2.6), (10.95, 3.4)), ((14.05, 3.4), (14.05, 2.6))):
        axis.annotate("", xy=end, xytext=start, arrowprops=arrow)
    axis.text(8.0, 6.05, "Airlinify pipeline: advisory pricing for one client airline (PIA, ISB to KHI)", ha="center", fontsize=21, fontweight="bold")
    axis.text(4.75, 1.5, "Every demand, seat-factor and revenue\nnumber comes from the simulator\nand is labelled Simulated.",
              ha="center", va="center", fontsize=16, color="#33475b")
    save(figure, "pipeline.png")


def mae(metadata: dict) -> None:
    overall = {row["model"]: row["mae_pkr"] for row in metadata["metrics"] if row["airline"] == "Overall"}
    names = [("Median by\nairline + baggage", SIMPLE_BASELINE_NAME, GREY), ("Median by airline +\nbaggage + lead time\n(served)", BASELINE_NAME, GREEN),
             ("LightGBM", "LightGBM", RED)]
    figure, axis = plt.subplots(figsize=(12, 6.5))
    values = [overall[key] for _, key, _ in names]
    bars = axis.bar([label for label, _, _ in names], values, color=[colour for *_, colour in names], width=0.6)
    for bar, value in zip(bars, values):
        axis.text(bar.get_x() + bar.get_width() / 2, value + 60, f"{value:,.0f}", ha="center", fontsize=20, fontweight="bold")
    split = metadata["split"]
    axis.set(ylabel="Holdout MAE (PKR, lower is better)", ylim=(0, max(values) * 1.18),
             title=f"Fare model on {split['test_rows']:,} held-out fares ({split['test_flights']} flights)")
    save(figure, "fare_model_mae.png")


def revenue(study: dict) -> None:
    rows = sorted(study["variants"][0]["policies"], key=lambda row: row["mean_revenue"])
    figure, axis = plt.subplots(figsize=(13, 7.5))
    means = np.array([row["mean_revenue"] for row in rows]) / 1e6
    errors = 1.96 * np.array([row["se_revenue"] for row in rows]) / 1e6
    colours = [GREEN if row["policy"] == study["best_serving_baseline"] else GREY for row in rows]
    axis.barh([LABELS[row["policy"]] for row in rows], means, xerr=errors, color=colours, capsize=6, error_kw={"lw": 2})
    for y, (mean, error) in enumerate(zip(means, errors)):
        axis.text(mean + error + 0.03, y, f"{mean:.2f}M", va="center", fontsize=17)
    axis.set(xlabel="Mean Simulated revenue per episode (PKR millions), 95% interval", xlim=(0, means.max() * 1.18),
             title=f"Policies on {study['partitions']['heldout']['flights']} held-out flights (Simulated, baseline scenario)")
    save(figure, "policy_revenue.png")


def behaviour(fares, model, config) -> None:
    result = behaviour_grid(fares, model, config)
    rows = [(day, factor) for day in DAYS for factor in FACTORS]
    grid = np.zeros((len(rows), len(POSITIONS)))
    for case in result["cases"]:
        grid[rows.index((case["days_out"], case["seat_factor"])), list(POSITIONS).index(case["position"])] = case["change_pct"]
    figure, axis = plt.subplots(figsize=(11, 15))
    limit = np.abs(grid).max()
    axis.imshow(grid, cmap="RdYlGn", vmin=-limit, vmax=limit, aspect="auto")
    for i in range(grid.shape[0]):
        for j in range(grid.shape[1]):
            axis.text(j, i, f"{grid[i, j]:+.0f}%", ha="center", va="center", fontsize=16)
    axis.set_xticks(range(len(POSITIONS)), [name.replace(" market", "\nmarket") for name in POSITIONS])
    axis.set_yticks(range(len(rows)), [f"{day} d, {factor:.0%}" for day, factor in rows])
    for boundary in range(len(FACTORS), len(rows), len(FACTORS)):
        axis.axhline(boundary - 0.5, color="white", lw=4)
    axis.set(ylabel="Days to departure, Simulated seat factor", title="Recommended change by the served rule\n(hypothetical inputs, one observed market)")
    axis.spines[:].set_visible(False)
    save(figure, "behaviour_heatmap.png")


def demand(sensitivity: dict) -> None:
    levels = sensitivity["levels"]
    policies = ["seat_factor", "time_based", "market_index", "match_lowest", "keep_current", "q_learning"]
    figure, axis = plt.subplots(figsize=(13, 7))
    width = 0.13
    x = np.arange(len(levels))
    for offset, policy in enumerate(policies):
        values = [level["policies"][policy]["mean_revenue"] / 1e6 for level in levels]
        axis.bar(x + (offset - 2.5) * width, values, width, label=LABELS[policy],
                 color=[GREEN, BLUE, "#6c8ea4", "#c9a227", GREY, RED][offset])
    axis.set_xticks(x, [f"{level['label']}\nwinner: {LABELS[level['winner']]}" for level in levels])
    axis.set(ylabel="Mean Simulated revenue (PKR millions)", title="The policy ranking depends on the assumed demand level")
    axis.legend(ncols=3, fontsize=15, loc="upper right", frameon=False)
    axis.set_ylim(0, max(level["policies"]["seat_factor"]["mean_revenue"] for level in levels) / 1e6 * 1.3)
    save(figure, "demand_sensitivity.png")


def training_curve(config, fares, model) -> None:
    """Replay the seeded Q-learning training (same code path) and plot mean reward per 1,000 episodes."""
    from datetime import date

    from src.pricing.recommend.seat_factor import demand_profile
    from src.pricing.rl import evaluate as ev
    from src.pricing.rl.qlearn import Q_SHAPE, greedy_action
    from src.pricing.rl.policy import Q_TABLE_PATH
    from src.pricing.sim.env import PRICE_CHANGES
    from src.pricing.sim.evaluate import eligible_quotes

    sim, rl = demand_profile(config), config.rl
    quotes = eligible_quotes(fares, model, config)
    train, _, _ = ev.split_quotes(quotes, date.fromisoformat(model["metadata"]["split"]["departure_cutoff"]))
    openings, _ = ev.evaluation_openings(quotes, config, sim, fares, "baseline")
    train_seed, action_seed, _, _ = np.random.SeedSequence(sim.seed).spawn(4)
    rng, table, rewards = np.random.default_rng(action_seed), np.zeros(Q_SHAPE), []
    for i, env in enumerate(ev._training_episodes(train, config, sim, train_seed, openings)):
        progress = min(1, i / max(1, rl.training_episodes - 1))
        epsilon = (1 - progress) * rl.initial_exploration + progress * rl.final_exploration
        state, _ = env.reset()
        total = 0.0
        while state is not None:
            action = int(rng.integers(len(PRICE_CHANGES))) if rng.random() < epsilon else greedy_action(table, state)
            following, reward, _, _, _ = env.step(action)
            target = reward if following is None else reward + rl.discount * table[following].max()
            table[state][action] += rl.learning_rate * (target - table[state][action])
            state, total = following, total + reward
        rewards.append(total)
    if not np.array_equal(table, np.load(ROOT / Q_TABLE_PATH)):
        raise SystemExit("The replayed Q-table differs from models/v2/q_table_varied_seat_factor.npy. Rebuild the study first.")
    blocks = np.array(rewards).reshape(-1, 1000).mean(axis=1) / 1e3
    figure, axis = plt.subplots(figsize=(12, 6.5))
    axis.plot(range(1, len(blocks) + 1), blocks, marker="o", lw=3, ms=10, color=GREEN)
    axis.set(xlabel="Training block (1,000 episodes each; exploration falls from 1.00 to 0.05)",
             ylabel="Simulated revenue per\nepisode (PKR thousands)",
             title="Q-learning training reward (baseline scenario, training flights)")
    axis.set_ylim(0, blocks.max() * 1.2)
    save(figure, "q_learning_training_curve.png")


def main() -> None:
    model = joblib.load(ROOT / MODEL_PATH)
    pipeline()
    mae(model["metadata"])
    revenue(json.loads((ROOT / "models/v2/varied_seat_factor_policy.json").read_text(encoding="utf-8")))
    behaviour(read_fares(), model, load_config())
    demand(json.loads((ROOT / "models/v2/demand_sensitivity.json").read_text(encoding="utf-8")))
    training_curve(load_config(), read_fares(), model)


if __name__ == "__main__":
    main()
