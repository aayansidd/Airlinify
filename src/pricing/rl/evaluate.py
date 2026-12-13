"""Train the client agent and compare fixed policies on held-out simulated flights."""

import hashlib
import json
from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from src.pricing.audit.loads import as_observation, saved_loads
from src.pricing.audit.log import AUDIT_PATH
from src.pricing.config import PricingConfig, load_config
from src.pricing.data.clean import LONG_PATH, _write_text, data_summary, read_fares
from src.pricing.data.loads import LoadObservation, load_rows
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.recommend.baselines import baseline_prices
from src.pricing.recommend.seat_factor import complete_load, demand_profile, expected_factor, pace_class, seat_factor_price, select_real, simulated_opening
from src.pricing.recommend.service import FareQuote, seat_factor_advice
from src.pricing.rl.policy import (
    COMPARISON_POLICIES, POLICY_LABELS, Q_TABLE_PATH, SERVEABLE_RULES, STUDY_PATH, STUDY_VERSION, qualifies, scenario_path, study_settings_hash,
)
from src.pricing.rl.qlearn import greedy_action, train_q_table
from src.pricing.sim.demand import SimulatorSettings, simulated_draws
from src.pricing.sim.env import PRICE_CHANGES, PricingEnv
from src.pricing.sim.evaluate import eligible_quotes, sensitivity_variants
from src.pricing.sim.scenarios import DEFAULT_SCENARIO, SCENARIO_LABELS, SimulationScenario

REPORT_PATH = Path("reports/seat_factor_variation.md")
PLOT_PATH = Path("reports/seat_factor_variation.png")
CAPACITY_PATH = Path("reports/pia_capacity_needed.csv")
MULTIPLIERS = tuple(percent / 100 for percent in range(70, 151, 5))


def split_quotes(quotes: list[FareQuote], cutoff: date) -> tuple[list[FareQuote], list[FareQuote], list[FareQuote]]:
    """Use the fare model's forward cutoff for holdout and earlier dates for tuning and training."""
    earlier = sorted({quote.departure.date() for quote in quotes if quote.departure.date() < cutoff})
    heldout = [quote for quote in quotes if quote.departure.date() >= cutoff]
    if len(earlier) < 2 or not heldout:
        raise ValueError("RL needs two earlier PIA departure dates and at least one on or after the fare-model holdout cutoff.")
    tune_start = earlier[-max(1, len(earlier) // 4)]
    train = [quote for quote in quotes if quote.departure.date() < tune_start]
    tune = [quote for quote in quotes if tune_start <= quote.departure.date() < cutoff]
    return train, tune, heldout


def scenario_batches(quotes: list[FareQuote], count: int, config: PricingConfig, sim: SimulatorSettings, seed: np.random.SeedSequence,
                     openings: dict | None = None):
    """Sample flights uniformly and build common booking draws for each flight's sampled episodes."""
    choose_seed, draw_seed = seed.spawn(2)
    selection = np.random.default_rng(choose_seed).integers(len(quotes), size=count)
    counts = np.bincount(selection, minlength=len(quotes))
    for quote, n, flight_seed in zip(quotes, counts, draw_seed.spawn(len(quotes)), strict=True):
        if n:
            capacity = openings[(quote.route, quote.identity)].capacity if openings is not None else sim.seats(config.client_airline, quote.identity, quote.route)
            yield quote, simulated_draws(
                departure=quote.departure, days_to_departure=quote.days, expected_fare=quote.expected,
                capacity=capacity, rivals=quote.market["n_rivals"],
                scenarios=int(n), settings=sim, seed=flight_seed,
            )


def _training_episodes(quotes: list[FareQuote], config: PricingConfig, sim: SimulatorSettings, seed: np.random.SeedSequence, openings: dict):
    order_seed, batch_seed = seed.spawn(2)
    order = np.random.default_rng(order_seed)
    remaining = config.rl.training_episodes
    while remaining:
        count = min(remaining, 500)
        episodes = [
            PricingEnv(quote, draws, index, sim.price_sensitivity, opening_seats=openings[(quote.route, quote.identity)].seats_sold,
                       seat_settings=config.seat_factor)
            for quote, draws in scenario_batches(quotes, count, config, sim, batch_seed.spawn(1)[0], openings)
            for index in range(len(draws.reference))
        ]
        order.shuffle(episodes)
        yield from episodes
        remaining -= count


def _tune_multiplier(quotes: list[FareQuote], config: PricingConfig, sim: SimulatorSettings, seed: np.random.SeedSequence, openings: dict) -> float:
    revenue = dict.fromkeys(MULTIPLIERS, 0.0)
    for quote, draws in scenario_batches(quotes, config.rl.tuning_episodes, config, sim, seed, openings):
        available = draws.capacity - openings[(quote.route, quote.identity)].seats_sold
        for multiplier in MULTIPLIERS:
            price = quote.clip_price(quote.current * multiplier)
            revenue[multiplier] += float(draws.bookings(price, sim.price_sensitivity, available).sum() * price)
    return max(MULTIPLIERS, key=lambda multiplier: (revenue[multiplier], -abs(multiplier - 1)))


def _episode_result(env: PricingEnv, policy: str, config: PricingConfig, multiplier: float, table: np.ndarray,
                    random_actions: np.ndarray) -> tuple[float, int, float]:
    total = 0.0
    state, _ = env.reset()
    while state is not None:
        if policy == "q_learning":
            state, revenue, _, _, _ = env.step(greedy_action(table, state))
        elif policy == "random":
            state, revenue, _, _, _ = env.step(int(random_actions[env.day]))
        elif policy == "seat_factor":
            price, _ = seat_factor_price(env.price, env.quote.market["median"] if env.day == 0 else env.rival_median,
                env.days_remaining, 1 - env.remaining / env.draws.capacity, env.expected_curve[env.day],
                env.quote.high, config.seat_factor)
            state, revenue, _, _, _ = env.quote_step(price)
        else:
            quote = env.quote
            if policy == "fixed_multiplier":
                price = quote.current * multiplier
            else:
                prices = baseline_prices(quote.current, quote.expected, env.days_remaining,
                                         {"median": env.rival_median, "lowest": env.rival_lowest}, config.recommender)
                price = prices[policy]
            state, revenue, _, _, _ = env.quote_step(price)
        total += revenue
    seats = env.draws.capacity - env.remaining
    return total, seats, seats / env.draws.capacity


def _evaluate(quotes: list[FareQuote], config: PricingConfig, sim: SimulatorSettings, seed: np.random.SeedSequence,
              table: np.ndarray, multiplier: float, openings: dict) -> list[dict]:
    market_seed, control_seed = seed.spawn(2)
    control = np.random.default_rng(control_seed)
    shifts = sensitivity_variants(sim)
    evaluations = [{policy: [] for policy in COMPARISON_POLICIES} for _ in shifts]
    for quote, draws in scenario_batches(quotes, config.rl.heldout_episodes, config, sim, market_seed, openings):
        random_actions = control.integers(len(PRICE_CHANGES), size=draws.reference.shape)
        for number, (_, sensitivity_factor) in enumerate(shifts):
            for i, actions in enumerate(random_actions):
                env = PricingEnv(quote, draws, i, sim.price_sensitivity * sensitivity_factor,
                                 opening_seats=openings[(quote.route, quote.identity)].seats_sold, seat_settings=config.seat_factor)
                for policy, results in evaluations[number].items():
                    results.append(_episode_result(env, policy, config, multiplier, table, actions))
    variants = []
    for (label, sensitivity_factor), outcomes in zip(shifts, evaluations, strict=True):
        samples = {policy: np.asarray(rows) for policy, rows in outcomes.items()}
        policies = [
            {"policy": policy, "mean_revenue": float(values[:, 0].mean()), "std_revenue": float(values[:, 0].std()),
             "se_revenue": float(values[:, 0].std(ddof=1) / np.sqrt(len(values))), "episodes": int(len(values)),
             "mean_seats": float(values[:, 1].mean()), "mean_load_factor": float(values[:, 2].mean())}
            for policy, values in samples.items()
        ]
        best = max((row for row in policies if row["policy"] != "q_learning"), key=lambda row: row["mean_revenue"])
        served = max((row for row in policies if row["policy"] in SERVEABLE_RULES), key=lambda row: row["mean_revenue"])
        paired = samples["q_learning"][:, 0] - samples[best["policy"]][:, 0]
        lift = float(paired.mean())
        variants.append({
            "label": label, "sensitivity": sim.price_sensitivity * sensitivity_factor, "policies": policies,
            "best_baseline": best["policy"], "best_serving_baseline": served["policy"],
            "winner": max(policies, key=lambda row: row["mean_revenue"])["policy"],
            "lift_pkr": lift, "lift_pct": 100 * lift / best["mean_revenue"] if best["mean_revenue"] else None,
            "paired_win_rate": float((paired > 0).mean()),
        })
    return variants


def _partition(quotes: list[FareQuote]) -> dict:
    dates = [quote.departure.date() for quote in quotes]
    days = [quote.days for quote in quotes]
    return {"flights": len(quotes), "start": min(dates).isoformat(), "end": max(dates).isoformat(),
            "earliest_lead_days": min(days), "longest_lead_days": max(days)}


def _distribution(quotes: list[FareQuote], openings: dict, config: PricingConfig) -> dict:
    samples = [(quote, openings[(quote.route, quote.identity)].seat_factor)
               for quote in quotes if openings[(quote.route, quote.identity)].load_source == "simulated"]
    paces = [pace_class(factor - expected_factor(quote.days, config.seat_factor), config.seat_factor.pace_threshold)
             for quote, factor in samples]
    actions = [seat_factor_advice(quote, quote.days, factor, config)["action"] for quote, factor in samples]
    buckets = []
    for low, high in ((0, 7), (7, 14), (14, 21), (21, 30), (30, np.inf)):
        values = [factor for quote, factor in samples if low <= quote.days < high]
        if values:
            buckets.append({"label": f"{low}–<{high}" if high < np.inf else "30+", "flights": len(values),
                            "min": min(values), "median": float(np.median(values)), "max": max(values)})
    return {"flights": len(samples), "paces": {name: paces.count(name) for name in ("ahead", "on_pace", "behind")}, "buckets": buckets,
            "seat_factor_actions": {name: actions.count(name) for name in ("decrease", "hold", "increase")}}


def _served(study: dict) -> str:
    return "q_learning" if study["eligible"] else study["best_serving_baseline"]


def _report(studies: dict, config: PricingConfig) -> str:
    baseline = studies[DEFAULT_SCENARIO]
    held = baseline["partitions"]["heldout"]
    lines = [
        f"# {config.client_airline} seat-factor variation", "",
        f"**Default advisory policy · {POLICY_LABELS[_served(baseline)]}.** The results come from {baseline['heldout_episodes']:,} matched Simulated runs per condition "
        f"on {held['flights']} held-out flights departing {held['start']} to {held['end']}.", "",
        "Opening bookings use a seeded flight effect, weekend and configured peak effects, correlated daily shocks and a logistic response to fare divided by market reference. "
        f"The representative listed fare and market median at the first quote stand in for the unavailable earlier price path. The run used {len(config.seat_factor.opening_demand.peak_dates)} configured peak dates. "
        "Price premiums can depress occupancy even close to departure. These mixes are hypothetical.", "",
        f"The expected curve is independent. The existing ±{100 * config.seat_factor.pace_threshold:g} percentage-point band is retained because the baseline replay produces all three pace classes.", "",
        "| Simulated scenario | Flights | Ahead | On pace | Behind | Seat-factor rule decreases / holds / increases |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for scenario, study in studies.items():
        summary = study["opening_distribution"]
        counts = [f"{count} ({count / summary['flights']:.1%})" if summary["flights"] else "—" for count in summary["paces"].values()]
        actions = " / ".join(map(str, summary["seat_factor_actions"].values()))
        lines.append(f"| {SCENARIO_LABELS[scenario]} | {summary['flights']} | {' | '.join(counts)} | {actions} |")
    lines += ["", "| Simulated scenario | Days out | Flights | Min seat factor | Median | Max |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for scenario, study in studies.items():
        for bucket in study["opening_distribution"]["buckets"]:
            lines.append(f"| {SCENARIO_LABELS[scenario]} | {bucket['label']} | {bucket['flights']} | {bucket['min']:.1%} | "
                         f"{bucket['median']:.1%} | {bucket['max']:.1%} |")
    lines += ["", "## Held-out policy winners", "", "| Simulated scenario | Sensitivity | Winner | Mean Simulated revenue (PKR) | Advisory at configured sensitivity |",
              "| --- | --- | --- | ---: | --- |"]
    for scenario, study in studies.items():
        for variant in study["variants"]:
            winner = max(variant["policies"], key=lambda row: row["mean_revenue"])
            lines.append(f"| {SCENARIO_LABELS[scenario]} | {variant['label']} | {POLICY_LABELS[winner['policy']]} | "
                         f"{winner['mean_revenue']:,.0f} | {POLICY_LABELS[_served(study)]} |")
    lines += [
        "", "Opening seats are held fixed within each scenario while future price sensitivity varies. The same sampled flights and seeded future market paths are shared across policies. "
        "Timely DCS or Manual readings take priority. The flat multiplier is retuned on separate flights within each scenario. "
        "Q-learning has seat factor and pace in its state and was retrained for each scenario. It serves only if it beats all comparators at all three sensitivities. "
        "Random is a control. Guardrails apply throughout. Revenue counts simulated receipts on new bookings before expenses.", "",
        "[Simulated policy plot](seat_factor_variation.png) · [Behaviour test](recommendation_behaviour.md)", "",
    ]
    for scenario, study in studies.items():
        for variant in study["variants"]:
            lines += [f"### {SCENARIO_LABELS[scenario]} · {variant['label']}", "",
                      "| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |",
                      "| --- | ---: | ---: | ---: | ---: | ---: |"]
            for row in sorted(variant["policies"], key=lambda item: -item["mean_revenue"]):
                policy = POLICY_LABELS[row["policy"]]
                if row["policy"] == "fixed_multiplier":
                    policy += f" ({study['fixed_multiplier']:.2f}×)"
                lines.append(f"| {policy} | {row['mean_revenue']:,.0f} | {row['se_revenue']:,.0f} | {row['std_revenue']:,.0f} | {row['mean_seats']:.1f} | {row['mean_load_factor']:.1%} |")
            lines.append("")
    return "\n".join(lines)


def _plot(studies: dict) -> Figure:
    figure = Figure(figsize=(13, 4.5), layout="constrained")
    axes = figure.subplots(1, len(studies), sharex=True)
    for axis, (scenario, study) in zip(axes, studies.items(), strict=True):
        ranking = sorted(study["variants"][0]["policies"], key=lambda row: row["mean_revenue"])
        axis.barh([POLICY_LABELS[row["policy"]] for row in ranking], [row["mean_revenue"] / 1e6 for row in ranking],
                  color=["#187c6a" if row["policy"] == _served(study) else "#7296ac" for row in ranking])
        axis.set(xlabel="Mean Simulated revenue (million PKR)", title=SCENARIO_LABELS[scenario])
    return figure


def _train_scenario(config, sim, partitions, quotes, openings, metadata, scenario) -> dict:
    train, tune, heldout = partitions
    train_seed, action_seed, tuning_seed, test_seed = np.random.SeedSequence(sim.seed).spawn(4)
    table = train_q_table(_training_episodes(train, config, sim, train_seed, openings), config.rl, np.random.default_rng(action_seed))
    multiplier = _tune_multiplier(tune, config, sim, tuning_seed, openings)
    variants = _evaluate(heldout, config, sim, test_seed, table, multiplier, openings)
    contents = BytesIO()
    np.save(contents, table, allow_pickle=False)
    table_data = contents.getvalue()
    study = {
        "study_version": STUDY_VERSION, "client_airline": config.client_airline, "is_simulated": True,
        "simulation_scenario": scenario, "simulation_scenario_label": SCENARIO_LABELS[scenario],
        "model_version": metadata["model_version"], "data_hash": metadata["data_hash"], "settings_hash": study_settings_hash(config),
        "q_table_sha256": hashlib.sha256(table_data).hexdigest(), "seed": sim.seed,
        "fixed_multiplier": multiplier, "best_serving_baseline": variants[0]["best_serving_baseline"],
        "eligible": qualifies(variants), "variants": variants,
        "partitions": {"training": _partition(train), "tuning": _partition(tune), "heldout": _partition(heldout)},
        "heldout_opening_sources": pd.Series([openings[(q.route, q.identity)].load_source for q in heldout]).value_counts().to_dict(),
        "opening_distribution": _distribution(quotes, openings, config),
        **config.rl.model_dump(include={"training_episodes", "tuning_episodes", "heldout_episodes"}),
    }
    table_path = scenario_path(Q_TABLE_PATH, scenario)
    table_path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=table_path.parent) as directory:
        staged = Path(directory) / table_path.name
        staged.write_bytes(table_data)
        staged.replace(table_path)
    _write_text(scenario_path(STUDY_PATH, scenario), json.dumps(study, indent=2))
    return study


def train_and_evaluate() -> dict:
    """Train each scenario with independent artifacts using the same matched episode seeds."""
    config = load_config()
    sim = demand_profile(config)
    fares = read_fares()
    metadata_model = joblib.load(MODEL_PATH)
    provenance = data_summary(fares, LONG_PATH)
    metadata = metadata_model["metadata"]
    if metadata.get("data_hash") != provenance["data_hash"]:
        raise ValueError("The fare model predates the archive. Run scripts/refresh_data.py --retrain first.")
    quotes = eligible_quotes(fares, metadata_model, config)
    partitions = split_quotes(quotes, date.fromisoformat(metadata["split"]["departure_cutoff"]))
    studies = {}
    for scenario in SCENARIO_LABELS:
        openings, unresolved = evaluation_openings(quotes, config, sim, fares, scenario)
        studies[scenario] = _train_scenario(config, sim, partitions, quotes, openings, metadata, scenario)
    _write_text(REPORT_PATH, _report(studies, config))
    _write_text(CAPACITY_PATH, pd.DataFrame(unresolved, columns=["route", "flight_id", "departure_pkt", "flight_code"]).to_csv(index=False))
    _plot(studies).savefig(PLOT_PATH, dpi=140)
    return studies


def evaluation_openings(quotes: list[FareQuote], config: PricingConfig, sim: SimulatorSettings, fares: pd.DataFrame,
                        scenario: SimulationScenario = DEFAULT_SCENARIO) -> tuple[dict, list[dict]]:
    """Resolve only readings available by each historical quote, with no future information."""
    groups = fares.loc[fares["airline"].eq(config.client_airline)].groupby(["origin", "destination", "flight_id"])
    saved: dict[tuple[str, str], list[LoadObservation]] = {}
    for item in saved_loads(AUDIT_PATH):
        saved.setdefault((item["route"], item["flight_id"]), []).append(as_observation(item))
    openings, unknown_capacity = {}, []
    for quote in quotes:
        key = quote.route, quote.identity
        group = groups.get_group((*quote.route.split("-"), quote.identity))
        records = [*load_rows(group, before=quote.as_of), *(x for x in saved.get(key, []) if x.load_asof_ts <= quote.as_of)]
        capacity = sim.seats(config.client_airline, quote.identity, quote.route)
        real = select_real(records, capacity)
        openings[key] = complete_load(real, capacity) if real else simulated_opening(quote, capacity, config, sim, scenario)
        if not (real and real.capacity is not None) and sim.capacity_override(config.client_airline, quote.identity, quote.route) is None:
            unknown_capacity.append({"route": quote.route, "flight_id": quote.identity, "departure_pkt": quote.departure.isoformat(),
                                     "flight_code": group.iloc[0]["flight_code"]})
    return openings, unknown_capacity
