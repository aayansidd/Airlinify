"""Write docs/NUMBERS.md, the single source of truth for every number in the README, docs, slides and video.

It reads only generated artifacts (fares_long.csv, the fare-model metadata, the policy studies,
policy_uncertainty.json and demand_sensitivity.json), recomputes the three demo flights through the
API, and runs pytest for the test count. The output is deterministic, so a fresh clone reproduces it.

    python scripts/make_numbers.py            write docs/NUMBERS.md
    python scripts/make_numbers.py --check    exit 1 if docs/NUMBERS.md differs from the artifacts
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from src.pricing.config import load_config
from src.pricing.data.clean import LONG_PATH, data_summary, read_fares
from src.pricing.models.fare_model import BASELINE_NAME, MODEL_PATH, SIMPLE_BASELINE_NAME

OUTPUT = ROOT / "docs" / "NUMBERS.md"
LABELS = {
    "seat_factor": "Seat factor", "time_based": "Time-based", "market_index": "Index to median",
    "match_lowest": "Match lowest", "keep_current": "Keep current", "random": "Random control",
    "q_learning": "Q-learning", "fixed_multiplier": "Flat multiplier, tuned",
}
TESTS_PATTERN = r"Tests passing: \*\*(\d+)\*\*"


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _pytest(*extra: str) -> int:
    """Run pytest and return the number of passing tests, stopping if anything fails."""
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *extra], cwd=ROOT, capture_output=True, text=True)
    passed = re.search(r"(\d+) passed", result.stdout)
    if result.returncode or re.search(r"\d+ (failed|error)", result.stdout) or not passed:
        raise SystemExit("The test suite does not pass, so NUMBERS.md was not confirmed.\n" + result.stdout[-1500:])
    return int(passed.group(1))


def count_tests() -> int:
    """Count passing tests other than tests/test_numbers.py, which checks this file (it adds one)."""
    return _pytest("--ignore", str(ROOT / "tests" / "test_numbers.py")) + 1


def pkr(value: float) -> str:
    return f"{value:,.0f}"


def policy_table(study: dict) -> list[str]:
    lines = ["| Rank | Policy | Mean Simulated revenue (PKR) | Standard error | 95% interval (PKR) | Mean load |",
             "| ---: | --- | ---: | ---: | --- | ---: |"]
    for rank, row in enumerate(sorted(study["variants"][0]["policies"], key=lambda item: -item["mean_revenue"]), 1):
        mean, se = row["mean_revenue"], row["se_revenue"]
        name = LABELS[row["policy"]] + (f" ({study['fixed_multiplier']:.2f}x)" if row["policy"] == "fixed_multiplier" else "")
        if row["policy"] == study["best_serving_baseline"]:
            name = f"**{name} (served)**"
        lines.append(f"| {rank} | {name} | {pkr(mean)} | {pkr(se)} | {pkr(mean - 1.96 * se)} to {pkr(mean + 1.96 * se)} | {row['mean_load_factor']:.1%} |")
    return lines


PAIRED_HEADER = ["| Comparison | Mean difference (PKR) | Paired SE | 95% interval | Episodes won | Flights won | Flight-level 95% interval |",
                 "| --- | ---: | ---: | --- | ---: | ---: | --- |"]


def paired(label: str, pair: dict) -> str:
    (low, high), (f_low, f_high) = pair["ci95"], pair["flight_level_ci95"]
    return (f"| {label} | {pair['mean_diff']:+,.0f} | {pair['se_diff']:,.0f} | {pkr(low)} to {pkr(high)} | {pair['episodes_won']:.1%} | "
            f"{pair['flights_won']} of {pair['flights']} | {pkr(f_low)} to {pkr(f_high)} |")


def worked_step(case: dict, settings) -> str:
    """Show the seat-factor arithmetic for one demo flight, using config thresholds."""
    gap = case["seat_factor"] - case["expected_seat_factor"]
    step = min(settings.max_step, max(settings.min_step, abs(gap) * settings.step_per_gap))
    if case["pace"] == "on_pace":
        return f"gap {gap:+.3f} is within +/-{settings.pace_threshold:.2f}, so the pace is on pace and the fare is held"
    direction = "cut" if case["action"] == "decrease" else "raise"
    return (f"gap {gap:+.3f}; step = min({settings.max_step:.2f}, max({settings.min_step:.2f}, |gap| x {settings.step_per_gap:.2f})) = {step:.4f}; "
            f"{direction} {pkr(case['current_price'])} x (1 {'-' if direction == 'cut' else '+'} {step:.4f}) = {pkr(case['recommended_price'])}")


def build(tests: int | None = None) -> str:
    import joblib

    from demo_cases import compute_cases

    fares = read_fares(LONG_PATH)
    metadata = joblib.load(MODEL_PATH)["metadata"]
    digest = data_summary(fares, LONG_PATH)["data_hash"]
    base = load("models/v2/varied_seat_factor_policy.json")
    high = load("models/v2/varied_seat_factor_policy_high_variation.json")
    stress = load("models/v2/varied_seat_factor_policy_stress_test.json")
    uncertainty = load("models/v2/policy_uncertainty.json")
    demand = load("models/v2/demand_sensitivity.json")
    for name, artifact in (("policy_uncertainty.json", uncertainty), ("demand_sensitivity.json", demand)):
        if artifact["data_hash"] != digest or artifact["model_version"] != metadata["model_version"]:
            raise SystemExit(f"{name} is out of date. Run scripts/bootstrap.py first.")
    seat = load_config().seat_factor
    ub, us = uncertainty["scenarios"]["baseline"], uncertainty["scenarios"]["stress_test"]
    split = metadata["split"]
    priced = fares.loc[fares["price_pkr"].gt(0)]
    modelling = fares.loc[fares["is_domestic_direct"] & fares["price_pkr"].gt(0) & fares["fare_class"].ne("unknown")]
    overall = {row["model"]: row for row in metadata["metrics"] if row["airline"] == "Overall"}
    simple, lead, lgbm = overall[SIMPLE_BASELINE_NAME], overall[BASELINE_NAME], overall["LightGBM"]
    pia = {row["model"]: row for row in metadata["metrics"] if row["airline"] == "PIA"}
    part, q = base["partitions"], ub["q_learning"]
    hind = ub["hindsight_vs_seat_factor"]
    levels = demand["levels"]
    lines = [
        "# Numbers", "",
        "Generated by `scripts/make_numbers.py` from the current artifacts. Do not edit by hand; run "
        "`python scripts/make_numbers.py` to regenerate and `--check` to verify. The README, docs, slides and video quote only these "
        "numbers. Every revenue, seat-factor, pace and load number is **Simulated**.", "",
        f"Fare model `{metadata['model_version']}`. Data fingerprint `{digest[:12]}`.", "",
        "## 1. Data", "",
        "| Item | Value |", "| --- | ---: |",
        f"| Observations after loading the three workbooks | {len(fares):,} |",
        f"| Observations with a listed price | {len(priced):,} |",
        f"| Distinct flights | {fares['flight_id'].nunique():,} |",
        f"| Scrape days | {fares['scrape_ts'].dt.normalize().nunique()} |",
        f"| Distinct scrape timestamps | {fares['scrape_ts'].nunique()} |",
        f"| Departures covered | {fares['departure_dt'].min().date()} to {fares['departure_dt'].max().date()} |",
        f"| Route | {', '.join(data_summary(fares, LONG_PATH)['routes'])} |",
        f"| Domestic direct subset used by the fare model | {len(modelling):,} fares from {modelling['flight_id'].nunique():,} flights |",
        f"| Fare-model training set | {split['train_rows']:,} fares from {split['train_flights']:,} flights |",
        f"| Fare-model holdout (later departures and later scrapes) | {split['test_rows']:,} fares from {split['test_flights']:,} flights |",
        f"| Holdout window | departures from {split['departure_cutoff']}, scrapes from {split['scrape_cutoff']} |",
        f"| Observations outside both partitions | {split['unused_rows']:,} |", "",
        "## 2. Fare model (holdout, PKR)", "",
        "Served fare model: **median by airline, baggage and lead time** (lowest overall holdout MAE). "
        "The served model is chosen on this same holdout, so its MAE is slightly optimistic.", "",
        "| Model | MAE | RMSE | MAPE | MAE on PIA (client) |", "| --- | ---: | ---: | ---: | ---: |",
        f"| Median by airline and baggage | {pkr(simple['mae_pkr'])} | {pkr(simple['rmse_pkr'])} | {simple['mape_pct']:.1f}% | {pkr(pia[SIMPLE_BASELINE_NAME]['mae_pkr'])} |",
        f"| **Median by airline, baggage and lead time (served)** | **{pkr(lead['mae_pkr'])}** | {pkr(lead['rmse_pkr'])} | {lead['mape_pct']:.1f}% | {pkr(pia[BASELINE_NAME]['mae_pkr'])} |",
        f"| LightGBM | {pkr(lgbm['mae_pkr'])} | {pkr(lgbm['rmse_pkr'])} | {lgbm['mape_pct']:.1f}% | {pkr(pia['LightGBM']['mae_pkr'])} |", "",
        f"LightGBM **lost** to the median baseline by {pkr(lgbm['mae_pkr'] - lead['mae_pkr'])} PKR MAE. "
        "A one-off experiment (not part of the pipeline, numbers not tracked) fitted LightGBM to the baseline's residual with strong "
        "regularisation; it did not beat the baseline on the forward-date holdout, so it was not kept.", "",
        "## 3. Pricing policies (Simulated, baseline scenario, configured demand)", "",
        f"{base['heldout_episodes']:,} matched episodes on {part['heldout']['flights']} held-out PIA flights departing "
        f"{part['heldout']['start']} to {part['heldout']['end']}. Training used {part['training']['flights']} flights and tuning {part['tuning']['flights']}. "
        f"Served: **{LABELS[base['best_serving_baseline']]}**. Q-learning eligible to serve: **{'yes' if base['eligible'] else 'no'}** "
        "(it must beat every comparator at all three price sensitivities).", "",
        *policy_table(base), "",
        "### Paired differences (same simulated markets)", "", *PAIRED_HEADER,
        paired("Seat factor minus time-based", ub["seat_factor_vs_time_based"]),
        paired("Seat factor minus index to median", ub["seat_factor_vs_market_index"]),
        paired("Q-learning minus random", ub["q_learning_vs_random"]),
        paired("Q-learning minus keep current", ub["q_learning_vs_keep_current"]), "",
        "### Hindsight flat multiplier (a bound that uses held-out data, not a competitor)", "",
        f"The flat multiplier tuned on separate flights was {ub['tuned_multiplier']:.2f}x ({pkr(ub['tuned_multiplier_mean_revenue'])} PKR). "
        f"The best flat multiplier chosen in hindsight on the held-out flights is **{ub['hindsight_multiplier']:.2f}x, {pkr(ub['hindsight_mean_revenue'])} PKR** "
        f"(SE {pkr(ub['hindsight_se'])}). Hindsight minus seat factor: {hind['mean_diff']:+,.0f} PKR (paired SE {pkr(hind['se_diff'])}, "
        f"95% interval {pkr(hind['ci95'][0])} to {pkr(hind['ci95'][1])}). **This is a statistical tie**: seat factor is not shown to beat a well-chosen flat price.", "",
        "## 4. Other demand scenarios (Simulated, configured demand)", "",
        f"High variation: served **{LABELS[high['best_serving_baseline']]}**, Q-learning eligible: {'yes' if high['eligible'] else 'no'}.", "",
        *policy_table(high), "",
        f"Stress test: served **{LABELS[stress['best_serving_baseline']]}**, Q-learning eligible: {'yes' if stress['eligible'] else 'no'}.", "",
        *policy_table(stress), "", *PAIRED_HEADER,
        paired("Seat factor minus time-based (stress test)", us["seat_factor_vs_time_based"]),
        paired("Hindsight flat multiplier minus seat factor (stress test)", us["hindsight_vs_seat_factor"]), "",
        "In the stress test **time-based beats seat factor**.", "",
        "## 5. Demand-level sensitivity (Simulated, baseline scenario)", "",
        f"Only `{demand['parameter']}` (bookings per day after the first quote) is scaled; everything else, including the seeds, is unchanged. "
        "Mean Simulated revenue in PKR millions, mean load in brackets.", "",
        "| Policy | " + " | ".join(f"{level['label']} (x{level['arrival_rate_factor']:g})" for level in levels) + " |",
        "| --- |" + " ---: |" * len(levels),
        *(f"| {LABELS[policy]} | " + " | ".join(f"{level['policies'][policy]['mean_revenue'] / 1e6:.3f} ({level['policies'][policy]['mean_load_factor']:.0%})"
                                               for level in levels) + " |"
          for policy in levels[0]["ranking"]),
        "| **Winner** | " + " | ".join(f"**{LABELS[level['winner']]}**" for level in levels) + " |",
        "| Seat factor rank (of 8) | " + " | ".join(str(level["seat_factor_rank"]) for level in levels) + " |", "",
        "The ranking depends on the assumed demand level; at the configured level nearly every flight sells out, so the policy that charges "
        "the most wins; only real load data can choose the right level.", "",
        "## 6. Q-learning diagnostics (baseline scenario)", "",
        "| Item | Value |", "| --- | ---: |",
        f"| Non-zero Q-table entries | {q['nonzero_q_entries']:,} of {q['q_entries']:,} ({q['nonzero_q_entries'] / q['q_entries']:.1%}) |",
        f"| Held-out decisions in states never learned (sample of {q['sampled_decisions']:,}) | {q['heldout_decisions_in_unlearned_states']:.1%} |",
        f"| Greedy action share: hold | {q['greedy_action_share']['+0%']:.1%} |",
        f"| Days left at the first quote, training flights (min / median / max) | {' / '.join(f'{v:g}' for v in q['lead_days_min_median_max']['train'])} |",
        f"| Days left at the first quote, held-out flights (min / median / max) | {' / '.join(f'{v:g}' for v in q['lead_days_min_median_max']['heldout'])} |", "",
        "## 7. Demo flights (baseline scenario, clean demo database)", "",
        "| Case | Flight | Current (PKR) | Recommended (PKR) | Change | Seat factor (Simulated) | Expected | Pace | Price index | Floor to ceiling (PKR) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |",
    ]
    cases = compute_cases()
    for case in cases:
        lines.append(f"| {case['case']} | {case['flight_id']} | {pkr(case['current_price'])} | {pkr(case['recommended_price'])} | {case['change_pct']:+.2f}% | "
                     f"{case['seat_factor']:.1%} | {case['expected_seat_factor']:.1%} | {case['pace'].replace('_', ' ')} | {case['price_index']:.3f} | "
                     f"{pkr(case['floor'])} to {pkr(case['ceiling'])} |")
    lines += ["", "Worked steps (thresholds from `config/config.yaml`, rule in `seat_factor_price`):", ""]
    lines += [f"- **{case['case']}**, market median {pkr(case['market_median'])}: {worked_step(case, seat)}." for case in cases]
    lines += ["", "Reasons shown to the analyst:", ""]
    lines += [f"- **{case['case']}**: {case['reason']}" for case in cases]
    lines += ["", "## 8. Tests", "", f"- Tests passing: **{count_tests() if tests is None else tests}**", ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Compare with docs/NUMBERS.md instead of writing it.")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    existing = OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n") if OUTPUT.exists() else ""
    if args.check:
        found = re.search(TESTS_PATTERN, existing)
        text = build(int(found.group(1)) if found else -1)
        if text != existing:
            import difflib
            sys.stdout.writelines(difflib.unified_diff(existing.splitlines(True), text.splitlines(True), "docs/NUMBERS.md", "regenerated"))
            print("\ndocs/NUMBERS.md is out of date. Run: python scripts/make_numbers.py")
            raise SystemExit(1)
        print("docs/NUMBERS.md is up to date.")
        return
    text = build()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    total = _pytest()
    claimed = int(re.search(TESTS_PATTERN, text).group(1))
    if total != claimed:
        raise SystemExit(f"The full suite passed {total} tests but NUMBERS.md says {claimed}. Re-run this script.")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}; the full suite ({total} tests, including the NUMBERS check) passes.")


if __name__ == "__main__":
    main()
