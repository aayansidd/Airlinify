"""Compare the original and revised demand response on matching held-out scenarios."""

import sys
from datetime import date
from pathlib import Path

import joblib
import numpy as np
from matplotlib.figure import Figure

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.pricing.config import load_config
from src.pricing.data.clean import _write_text, read_fares
from src.pricing.models.fare_model import MODEL_PATH
from src.pricing.recommend.seat_factor import demand_profile
from src.pricing.rl.evaluate import MULTIPLIERS, scenario_batches, split_quotes
from src.pricing.sim.demand import SimulatorSettings
from src.pricing.sim.evaluate import eligible_quotes, sensitivity_variants


def sweep(heldout, config, settings):
    """Measure revenue, occupancy, sellouts and clipping, starting from empty cabins for comparison."""
    shifts = sensitivity_variants(settings)
    market_seed = np.random.SeedSequence(settings.seed).spawn(4)[3].spawn(2)[0]
    prices = (*MULTIPLIERS, 1.6, 1.7, 1.8, 1.9, 2.0)
    results = np.zeros((len(shifts), len(prices), 5))
    for quote, draws in scenario_batches(heldout, config.rl.heldout_episodes, config, settings, market_seed):
        for j, (_, factor) in enumerate(shifts):
            sensitivity = settings.price_sensitivity * factor
            for i, multiplier in enumerate(prices):
                raw = round(quote.current * multiplier)
                bounded = quote.clip_price(raw)
                seats = draws.bookings(bounded, sensitivity)
                raw_seats = draws.bookings(raw, sensitivity)
                results[j, i] += [sum(seats * bounded), sum(seats / draws.capacity), sum(seats == draws.capacity),
                                  len(seats) * (raw != bounded), sum(raw_seats / draws.capacity)]
    return np.array(prices), results / config.rl.heldout_episodes


def run() -> None:
    """Write the measured diagnostics alongside the original Phase 6 report."""
    config = load_config()
    model = joblib.load(MODEL_PATH)
    _, _, heldout = split_quotes(eligible_quotes(read_fares(), model, config), date.fromisoformat(model["metadata"]["split"]["departure_cutoff"]))
    original, revised = SimulatorSettings.model_validate(config.simulator), demand_profile(config)
    figure = Figure(figsize=(11, 7), layout="constrained")
    axes = figure.subplots(2, 2)
    lines = ["# Phase 6.5 simulator verification", "",
             f"{len(heldout)} held-out PIA flights and {config.rl.heldout_episodes:,} matched Simulated scenarios per setting. "
             "This diagnostic starts with empty cabins under both profiles to isolate the effect of pricing and demand. "
             "The separate policy test starts with seats already booked at the snapshot.", "",
             "Phase 6 chose 1.05× on its independent tuning flights. At that multiplier the old default held-out test sold out in 87.3% of runs. "
             "The extra 5% collected more per ticket while barely reducing sales. The old full held-out grid peaked at 1.35×, and its less sensitive case still peaked at the 1.50× grid boundary. "
             "Aircraft capacity and price guardrails masked how demand responded over much of that grid.", "",
             "The revised assumption reduces starting purchase odds at the rival median from 50% to about 35% and increases price sensitivity from 3 to 4. "
             "The change targets less saturation and a clearer price response, without selecting a policy. It is a hypothetical shape check, with no DCS calibration.", ""]
    for i, (title, settings) in enumerate((("Original demand", original), ("Revised demand", revised))):
        prices, results = sweep(heldout, config, settings)
        grid_size = len(MULTIPLIERS)
        revenue_ax, seats_ax = axes[i]
        lines += [f"## {title}", "", "Each cell gives mean Simulated revenue (PKR) and Simulated sellout share.", "",
                  "| Multiplier | Default | Sensitivity −30% | Sensitivity +30% | Clipped by guardrails |",
                  "| ---: | ---: | ---: | ---: | ---: |"]
        for index, multiplier in enumerate(MULTIPLIERS):
            values = " | ".join(f"{row[index, 0]:,.0f} / {row[index, 2]:.1%}" for row in results)
            lines.append(f"| {multiplier:.2f}× | {values} | {results[0, index, 3]:.1%} |")
        lines.append("")
        for (label, _), row in zip(sensitivity_variants(settings), results, strict=True):
            peak = prices[row[:grid_size, 0].argmax()]
            low_demand = prices[np.flatnonzero(row[:, 4] < .5)[0]] if (row[:, 4] < .5).any() else None
            collapse = f"falls below 50% by {low_demand:.2f}×" if low_demand else "stays at or above 50% through 2.00×"
            lines.append(f"- {label}. Revenue peaks at {peak:.2f}× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor {collapse}.")
            revenue_ax.plot(prices[:grid_size], row[:grid_size, 0] / 1e6, label=label)
            line = seats_ax.plot(prices[:grid_size], row[:grid_size, 1] * 100, label=label)[0]
            seats_ax.plot(prices, row[:, 4] * 100, color=line.get_color(), linestyle=":")
        lines.append("")
        revenue_ax.set(title=title, xlabel="Listed fare multiplier (bounded)", ylabel="Mean Simulated revenue (million PKR)")
        seats_ax.set(xlabel="Listed fare multiplier · dotted before bounds", ylabel="Mean Simulated departure seat factor (%)", ylim=(0, 102))
        revenue_ax.axvline(1.05, color="gray", linestyle="--", linewidth=.8)
        revenue_ax.legend(fontsize=8)
    lines += ["[Simulated price-response plots](seat_factor_curve.png)", ""]
    figure.savefig("reports/seat_factor_curve.png", dpi=140)
    _write_text(Path("reports/seat_factor_curve.md"), "\n".join(lines))


if __name__ == "__main__":
    run()
