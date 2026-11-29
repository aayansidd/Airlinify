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
from src.pricing.recommend.seat_factor import complete_load, demand_profile, seat_factor_price, select_real, simulated_opening
from src.pricing.recommend.service import FareQuote
from src.pricing.rl.policy import (
    COMPARISON_POLICIES, POLICY_LABELS, Q_TABLE_PATH, SERVEABLE_RULES, STUDY_PATH, STUDY_VERSION, qualifies, study_settings_hash,
)
from src.pricing.rl.qlearn import greedy_action, train_q_table
from src.pricing.sim.demand import SimulatorSettings, simulated_draws
from src.pricing.sim.env import PRICE_CHANGES, PricingEnv
from src.pricing.sim.evaluate import eligible_quotes, sensitivity_variants

REPORT_PATH = Path("reports/seat_factor_results.md")
PLOT_PATH = Path("reports/seat_factor_policy_comparison.png")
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


def _report(study: dict) -> str:
    served = "q_learning" if study["eligible"] else study["best_serving_baseline"]
    heldout = study["partitions"]["heldout"]
    lines = [
        f"# {study['client_airline']} seat-factor policy comparison", "",
        f"**Advisory policy: {POLICY_LABELS[served]}.** "
        + ("Q-learning beat every comparator under all three demand settings." if study["eligible"]
           else "Q-learning failed the promotion requirement to beat every comparator under all three demand settings."), "",
        "| Simulated split | Flight options | Departure range | Episodes |", "| --- | ---: | --- | ---: |",
    ]
    for name, group in study["partitions"].items():
        label = "Held out" if name == "heldout" else name.capitalize()
        lines.append(f"| {label} | {group['flights']} | {group['start']} to {group['end']} | {study[f'{name}_episodes']:,} |")
    lines += [
        "", "Each flight contributes one baggage option, preferring no checked baggage. The held-out departures are also outside "
        "the fare model's training dates. Each policy sees the same seeded arrival and rival-price paths in each condition. "
        "The first decision uses the observed rival reference if available. The remaining days use seeded model-based rival prices. "
        "Future bookings start at the latest eligible scrape. Opening seats use real readings available as of that scrape or a seeded Poisson replay of the assumed booking curve. "
        f"Held-out opening sources: {', '.join(f'{source} {count}' for source, count in study['heldout_opening_sources'].items())}. "
        f"Held-out booking windows ranged from {heldout['earliest_lead_days']:.1f} to {heldout['longest_lead_days']:.1f} days. "
        "Long windows and the assumed arrival rates can lead to near-full simulated flights.", "",
        f"The fixed rule searches {MULTIPLIERS[0]:.2f}× to {MULTIPLIERS[-1]:.2f}× in 0.05× steps on the tuning flights; "
        f"it selected **{study['fixed_multiplier']:.2f}× of the initial listed fare**. It holds that bounded price through departure. "
        "Random is a control. If the Q-learning policy fails the comparison, the best deterministic baseline is served.", "",
        "Tabular Q-learning estimates the value of each price action from lead time, seat factor, booking pace, price versus the median, "
        "and weekday. The seat-factor rule uses those booking signals and the public market position. Daily reward is simulated ticket revenue on new bookings. Guardrails apply to all tested quotes; "
        "the advisory API offers the first price only and requires analyst review.", "",
        "Mean revenue is simulated ticket receipts per episode, before expenses. SD describes spread across episodes. "
        "Load is simulated seats sold divided by capacity, averaged over episodes. The paired win rate is the share of the same "
        "episodes where Q-learning earned strictly more than the strongest comparator for that sensitivity.", "",
    ]
    for variant in study["variants"]:
        lines += [
            f"## Simulated {variant['label']}", "",
            "| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |",
            "| --- | ---: | ---: | ---: | ---: |",
        ]
        for row in sorted(variant["policies"], key=lambda item: -item["mean_revenue"]):
            lines.append(f"| {POLICY_LABELS[row['policy']]} | {row['mean_revenue']:,.0f} | {row['std_revenue']:,.0f} | "
                         f"{row['mean_seats']:.1f} | {row['mean_load_factor']:.1%} |")
        lift_pct = f" ({variant['lift_pct']:+.2f}%)" if variant["lift_pct"] is not None else ""
        lines += ["", f"Best Simulated policy: **{POLICY_LABELS[variant['winner']]}**. "
                  f"Q-learning versus {POLICY_LABELS[variant['best_baseline']]}: "
                  f"**PKR {variant['lift_pkr']:+,.0f}{lift_pct}** in mean Simulated revenue; "
                  f"Simulated paired win rate **{variant['paired_win_rate']:.1%}**.", ""]
    lines += [
        "[Simulated performance and sensitivity plots](seat_factor_policy_comparison.png) · [Demand diagnostics](seat_factor_curve.md) · [Flights needing actual capacities](pia_capacity_needed.csv)", "",
        "Results depend on the given PIA routes, held-out flights, configured capacity, and the hypothetical booking response. "
        "Public listings provide no actual sales, demand or seat inventory. `150` is the default capacity assumption. Supply exact capacities by route and flight ID when possible. "
        "Phase 6 remains documented separately in [its original report](rl_results.md).", "",
    ]
    return "\n".join(lines)


def _plot(study: dict) -> Figure:
    figure = Figure(figsize=(11, 4.5), layout="constrained")
    revenue, sensitivity = figure.subplots(1, 2)
    variants = study["variants"]
    ranking = sorted(variants[0]["policies"], key=lambda row: row["mean_revenue"])
    revenue.barh([POLICY_LABELS[row["policy"]] for row in ranking], [row["mean_revenue"] / 1e6 for row in ranking],
                 color=["#187c6a" if row["policy"] == "q_learning" else "#7296ac" for row in ranking])
    revenue.set(xlabel="Mean Simulated revenue (million PKR)", title="Held-out policy comparison")
    sensitivity.barh([variant["label"] for variant in variants], [variant["lift_pkr"] / 1e3 for variant in variants],
                     color=["#187c6a" if variant["lift_pkr"] > 0 else "#bd6c55" for variant in variants])
    sensitivity.axvline(0, color="#40515b", linewidth=0.8)
    sensitivity.set(xlabel="Mean Simulated revenue gap (thousand PKR)", title="Q-learning vs. best comparator")
    return figure


def train_and_evaluate() -> dict:
    """Publish a reproducible policy study and its exact Q-table with provenance."""
    config = load_config()
    sim = demand_profile(config)
    fares = read_fares()
    model = joblib.load(MODEL_PATH)
    provenance = data_summary(fares, LONG_PATH)
    metadata = model["metadata"]
    if metadata.get("data_hash") != provenance["data_hash"]:
        raise ValueError("The fare model predates the archive. Run scripts/refresh_data.py --retrain first.")
    cutoff = date.fromisoformat(metadata["split"]["departure_cutoff"])
    quotes = eligible_quotes(fares, model, config)
    train, tune, heldout = split_quotes(quotes, cutoff)
    openings, unresolved = evaluation_openings(quotes, config, sim, fares)
    train_seed, action_seed, tuning_seed, test_seed = np.random.SeedSequence(sim.seed).spawn(4)
    table = train_q_table(_training_episodes(train, config, sim, train_seed, openings), config.rl, np.random.default_rng(action_seed))
    multiplier = _tune_multiplier(tune, config, sim, tuning_seed, openings)
    variants = _evaluate(heldout, config, sim, test_seed, table, multiplier, openings)
    contents = BytesIO()
    np.save(contents, table, allow_pickle=False)
    table_data = contents.getvalue()
    study = {
        "study_version": STUDY_VERSION, "client_airline": config.client_airline, "is_simulated": True,
        "model_version": metadata["model_version"], "data_hash": provenance["data_hash"], "settings_hash": study_settings_hash(config),
        "q_table_sha256": hashlib.sha256(table_data).hexdigest(), "seed": sim.seed,
        "fixed_multiplier": multiplier, "best_serving_baseline": variants[0]["best_serving_baseline"],
        "eligible": qualifies(variants), "variants": variants,
        "partitions": {"training": _partition(train), "tuning": _partition(tune), "heldout": _partition(heldout)},
        "heldout_opening_sources": pd.Series([openings[(q.route, q.identity)].load_source for q in heldout]).value_counts().to_dict(),
        **config.rl.model_dump(include={"training_episodes", "tuning_episodes", "heldout_episodes"}),
    }
    Q_TABLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=Q_TABLE_PATH.parent) as directory:
        staged = Path(directory) / Q_TABLE_PATH.name
        staged.write_bytes(table_data)
        staged.replace(Q_TABLE_PATH)
    _write_text(REPORT_PATH, _report(study))
    _write_text(CAPACITY_PATH, pd.DataFrame(unresolved, columns=["route", "flight_id", "departure_pkt", "flight_code"]).to_csv(index=False))
    _plot(study).savefig(PLOT_PATH, dpi=140)
    _write_text(STUDY_PATH, json.dumps(study, indent=2))
    return study


def evaluation_openings(quotes: list[FareQuote], config: PricingConfig, sim: SimulatorSettings, fares: pd.DataFrame) -> tuple[dict, list[dict]]:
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
        openings[key] = complete_load(real, capacity) if real else simulated_opening(quote, capacity, config, sim)
        if not (real and real.capacity is not None) and sim.capacity_override(config.client_airline, quote.identity, quote.route) is None:
            unknown_capacity.append({"route": quote.route, "flight_id": quote.identity, "departure_pkt": quote.departure.isoformat(),
                                     "flight_code": group.iloc[0]["flight_code"]})
    return openings, unknown_capacity
