# Flight Pricing Intelligence: Project Spec (v2, revenue-team edition)

> **For the AI coding agent (Claude Code / Codex).** This file **replaces** the earlier `PROJECT_SPEC.md`. Read it whole before doing anything.
> Work in the phases below, **in order**. Stop only at the **checkpoints** marked 🛑 (a human decision is needed there). Between checkpoints, continue without waiting, as long as tests pass.
> The human is a beginner at ML. Explain what you did in plain language, keep steps small, and keep reports short.

---

## 1. Product in one paragraph

A **B2B pricing intelligence tool for an airline's revenue management team**. It is not a consumer fare-search site. A revenue analyst opens it, picks a route and a departure date, and sees (a) the **current market fares** of every airline on that route (public fares scraped from Sastaticket), (b) **our client airline's own fares and where they sit against the market**, and (c) a **recommended price per flight** with a plain-English reason, so the client stays competitive without giving away revenue. Recommendations are **advisory**: the analyst accepts, edits or rejects each one. A **fare-prediction model** trained on real scraped data supplies the market reference price. A **rule-based recommender** is the dependable default; an **RL agent trained in a simulated market** is an optional upgrade that is used only if it beats the rules.

University course project. It must be **honest, explainable (viva-defensible), and demo-ready**, not just impressive-looking.

## 2. Users and what they need

- **Primary user: revenue / pricing analyst at the client airline.** Needs: "Where are we priced against rivals today? Which flights are over- or under-priced? What should I change, and why?"
- **Secondary user: revenue manager.** Needs: a summary view (price index by date, flights flagged), a record of what was recommended and what the analyst decided, and confidence that guardrails are respected.
- Design for **speed of scanning, sortable tables, clear flags, exportable output**, not marketing visuals.

## 3. Hard rules (do not break)

1. **Demand is simulated.** There is no real sales or booking data. Everything involving "seats sold", "revenue", "load factor" comes from a documented simulator and must be **labelled "Simulated"** in the API, the dashboard and the README. If real DCS load data (booked seats / capacity per flight) is later supplied, add a calibration script, but keep the label unless the model is truly fit on it.
2. **No price-fixing features.** The tool serves **one selected client airline** using **public scraped fares** plus that client's own data. Never build anything that shares one airline's private data with another or coordinates prices between competitors. Competitor data shown is public listings only.
3. **Never split data randomly by row.** Rows of the same flight are near-duplicates (fare tiers, repeated snapshots), so random splits leak. Split by `flight_id`, **and** do a forward-date holdout (train on earlier departure dates, test on the latest 7 to 10 days). Once multi-day scrapes exist, also split by scrape date.
4. **Never treat a missing price ("-") as zero or as "sold out."** It means: flight departed, not listed, or scrape failed.
5. **Do not use flight code as a model feature** (only about 17 domestic codes, so it would memorize).
6. **RL must earn its place.** The API always works with the rule-based recommender. RL is used only if it beats the best baseline on held-out simulated scenarios **and** survives the sensitivity test in Phase 6. Otherwise the API returns the best baseline's recommendation and says so (`policy_used`). Report this honestly.
7. **Recommendations are advisory and guard-railed.** Every recommended price is clipped to the client's configured floor and ceiling (default: 0.7x to 1.5x of the fare model's expected fare, and never below an optional `min_price_pkr` in config). The tool never "auto-publishes" prices.
8. **Do not delete or overwrite existing project files** without asking. If the existing repo conflicts with this spec, list the conflicts and ask.
9. **Environment:** Windows, official CPython 3.12 (`win-amd64`, **not** MinGW/MSYS2). Use a venv at `.venv`. Give Windows (cmd) commands. Pin versions in `requirements.txt`. Never commit secrets. No third-party data uploads.
10. Every phase ends with **runnable code, passing tests, and a short "how to run" note.**
11. **Be economical.** Do not re-read unchanged files, do not rewrite files needlessly, keep each report to a short paragraph plus commands. Do not add features that are not in this spec without asking.

## 4. The data

### 4.1 Sample files
- `data/raw/MASTER_FARES_TRACKER_ISB_KHI.xlsx` (legacy "wide" format, described below).
- `data/raw/3_times.xlsx`: **not yet described.** In Phase 0, open it, describe its structure, and say how it relates to the master file (same route? different snapshot times? a subset?). Do not use it in the pipeline until the human confirms.

### 4.2 Legacy "wide" format
One sheet, columns A to L:

| Col | Name | Notes |
|---|---|---|
| A | `Date` | Departure date like `21-Nov`. **Only filled on the first row of each day (merged cells): forward-fill.** No year: use **2026**. |
| B | `Departure` | Time like `02:00 PM` |
| C | `Airline` | e.g. Fly Jinnah, AirSial, PIA, Airblue, SouthAir (domestic); Qatar Airways, Gulf Air, Emirates, flydubai, flynas, Saudia, Pegasus, SriLankan (foreign) |
| D | `Flight Code` | e.g. `PF-126`. The same code can appear at two departure times on one date (retime). |
| E | `Tier Name` | Airline-specific fare names (about 28 distinct). Do **not** use as the common fare class. |
| F | `Baggage` | e.g. nil / 20kg / 23kg / 30kg. **Use as the standard fare-class feature.** |
| G to K | 5 snapshot columns | **Column headers are scrape timestamps**, e.g. `11:21:59AM 11/21/2026`, `02:54:23PM 11/21/2026`. Cells are text like `PKR 43,531` or `-`. |
| L | `DCS LOAD` | Almost entirely `-` / `Skipped` / blank. Ignore for now. |

The last data row is a **footer note** like `Route: ISB ➔ KHI | Type: One-Way`: drop it, but parse origin and destination from it.

Known facts about the sample: about 1,349 data rows, about 440 flights, departures 21 Nov to 21 Dec 2026, **all snapshots are from 21 Nov** (only the 11:21 AM and 2:54 PM columns are well filled), about 60% of fares are unchanged between those two snapshots. Foreign carriers (about 13% of rows) are priced far higher (up to about PKR 356k) and are probably connecting itineraries (the file has no stops column).

### 4.3 Target "long" schema (what the pipeline works with)
One row = one fare observed at one moment:

`scrape_ts, origin, destination, airline, flight_code, flight_id, departure_dt, fare_class (baggage kg or 'nil'), tier_name, price_pkr, days_to_departure, is_domestic_direct`

- `flight_id` = `{departure_date}_{departure_time}_{flight_code}`.
- `days_to_departure` = departure_dt minus scrape_ts, in fractional days.
- `is_domestic_direct` comes from a **config list of domestic airlines** (`config/config.yaml`). Revisit when the scraper adds a stops column.

### 4.4 Future scraper output (the loader must accept both)
A teammate's scraper will write daily CSVs to `data/raw/scrapes/*.csv` in long format. Expected columns (some optional): `scrape_ts, origin, destination, airline, flight_code, departure_dt, arrival_dt, duration, stops, cabin, tier_name, baggage, price, currency, taxes_included, seats_left, status (listed/not_listed/error), source`.
- Write a loader that normalises **both** the legacy xlsx and these CSVs into the long schema, and tolerates missing optional columns.
- The loader must be **append-only and idempotent**: loading the same file twice must not duplicate rows. Dedupe on `scrape_ts + flight_id + fare_class + tier_name`.

### 4.5 Cleaning rules
- Melt snapshot columns into rows; the header becomes `scrape_ts`.
- `PKR 43,531` becomes `43531.0`; `-` becomes NaN (drop NaN-price rows from modelling, but keep a count for the data-quality report).
- Drop rows where `scrape_ts` is after `departure_dt` (flight already flown).
- Remove exact duplicates; **flag** (don't silently drop) price outliers using per-airline robust z-scores or IQR, and log them.
- Standardise airline names and airport codes (ISB, KHI, LHE...).
- Produce `data/processed/fares_long.csv` and a **data-quality report** (`reports/data_quality.md`: row counts, missing %, outliers, date coverage, number of distinct scrape timestamps).
- **Spot-check helper:** print 10 random cleaned rows (date, time, airline, flight code, baggage, price, scrape time) so the human can compare them with the live Sastaticket page. These prices have not been verified yet.

## 5. Configuration (`config/config.yaml`)

Must include, with a comment on each:
- `client_airline`: **the airline this deployment serves. Ask the human to confirm it in Phase 0.**
- `domestic_airlines`: list used for `is_domestic_direct`.
- `price_guardrails`: `floor_multiplier` (0.7), `ceiling_multiplier` (1.5), optional `min_price_pkr`.
- `simulator`: capacity per flight, demand parameters, price sensitivity, competitor behaviour. **Every invented value must carry the comment `ASSUMPTION: no data behind this; calibrate with DCS loads if available`.**
- `recommender`: thresholds for flagging a flight as over- or under-priced against the market (for example price index above 1.10 or below 0.90).

## 6. Architecture

```
flight-pricing/
  PROJECT_SPEC.md  (this file; also copy to AGENTS.md and CLAUDE.md)
  README.md  requirements.txt
  config/config.yaml
  data/raw/  data/raw/scrapes/  data/processed/
  src/pricing/
    data/     load.py  clean.py  features.py
    models/   fare_model.py
    recommend/ baselines.py  service.py     # rule-based recommender (core)
    sim/      demand.py  env.py             # only built in Phase 5 and 6
    rl/       qlearn.py  evaluate.py        # only built in Phase 6
    api/      main.py  schemas.py
    audit/    log.py                        # recommendation + decision log
  models/     # saved artifacts (fare_model.joblib, q_table.npy, metadata.json)
  dashboard/  # Streamlit app (see Phase 4)
  reports/    # data_quality.md, fare_model.md, rl_results.md (with plots)
  scripts/    run_pipeline.py  train_fare.py  train_rl.py  start_all.bat
  tests/
```

## 7. Phases

**Phase order is deliberate:** a complete working product (data, model, rule-based recommender, API, dashboard) is finished **before** the simulator and RL are touched. If time or usage runs out after Phase 4, the project is still a complete demo.

### Phase 0: Inspect only (no file changes)
Look at the existing repo. Report: what exists, what runs, what conflicts with this spec, whether a React frontend exists and builds, what `3_times.xlsx` contains, and a short plan with time estimates. Ask the human to confirm `client_airline` and whether anyone on the team knows React.
🛑 **Checkpoint 1: wait for approval.**

### Phase 1: Data pipeline
Implement sections 4 and 5: loader, cleaning, long schema, data-quality report, spot-check helper, tests with a tiny fixture.
**Done when:** `python scripts/run_pipeline.py` produces `fares_long.csv` and the report, and tests pass. Continue straight to Phase 2 if tests pass.

### Phase 2: Fare model
- Scope: `is_domestic_direct == True` rows. Target: `log(price_pkr)`.
- Features: airline, days_to_departure, departure weekday, departure hour band (morning / afternoon / evening / night), fare_class (baggage kg), is_weekend. **No flight_code. No day-of-month or month** (with one scrape day they just duplicate days_to_departure). Add a holiday/peak flag only if the human supplies a list of dates.
- Baselines first: (a) median price by airline x fare_class, (b) that plus a days-to-departure bucket.
- Model: LightGBM (or sklearn HistGradientBoosting if LightGBM fails on Windows).
- Splits per hard rule 3. Report MAE, RMSE, MAPE and R² overall **and per airline**, for baselines and model, in PKR where meaningful.
- Save a feature-importance plot and `reports/fare_model.md`. The report must state: with one scrape day, the days_to_departure effect **cannot be read as a real pricing effect**, and the model cannot see demand, seats left or connecting itineraries.
- Add `predict_expected_fare(features) -> price`.
**Done when:** the model beats the baselines on held-out flights, or the report honestly says it doesn't.

### Phase 3: Rule-based recommender and API
**Recommender (`recommend/baselines.py`, `recommend/service.py`):** for one client flight, compute the market reference from the fare model and the current rival fares (lowest, median, mean of rivals on the same date), then apply simple, explainable policies:
1. keep the current price,
2. match the lowest competitor (within guardrails),
3. position at a configurable index against the market median,
4. time-based rule (raise by x% as departure nears).
The default served policy is the best of these on held-out scenarios once the simulator exists; until then it is policy 3, clearly labelled. Every recommendation is clipped by the guardrails (hard rule 7) and returns plain-English reasons.

**API (FastAPI, JSON, CORS enabled for the dashboard):**
- `GET /health` returns status and model_version.
- `GET /routes` returns routes, airlines, date range, last scrape time.
- `GET /market-prices?origin=ISB&destination=KHI&date=2026-12-05` returns the latest fare rows for all airlines that day: `flight_id, airline, flight_code, departure_dt, fare_class, price_pkr, scrape_ts, days_to_departure`.
- `GET /competitors?origin&destination&airline=Airblue&from&to` returns the client's price index against the market (lowest / median / mean of rivals) by date.
- `POST /recommend`, body `{origin, destination, airline, flight_code, departure_dt, fare_class, current_price (optional)}`. If `current_price` is omitted, use the latest observed price for that flight and fare class; if none exists, return 404 with an explanation. Response:
```json
{
  "current_price": 31500,
  "recommended_price": 29900,
  "action": "decrease",
  "change_pct": -5.1,
  "policy_used": "baseline:match_lowest",
  "baseline_recommendation": {"policy": "match_lowest", "price": 29500},
  "guardrails": {"floor": 24000, "ceiling": 51000, "applied": false},
  "expected_revenue": {"current": null, "recommended": null, "is_simulated": true},
  "explanation": ["Lowest rival fare is PKR 28,900", "9 days to departure", "Client is 9% above market median"],
  "competitor_snapshot": {"lowest": 28900, "median": 31200, "n_rivals": 4},
  "model_version": "..."
}
```
(`expected_revenue` stays null until the simulator exists in Phase 5.)
- `POST /decisions` records the analyst's decision on a recommendation (`accepted` / `edited` / `rejected`, final price, optional note). `GET /decisions` lists them. Stored in a local SQLite file or CSV in `data/processed/`. This is the **audit log**: it shows who decided what and when, and is useful for the report.
- `GET /model-info` returns fare-model metrics and, once available, RL-vs-baseline results.
- Pydantic schemas, input validation, clear errors (a date with no data returns 404 with an explanation). Tests with FastAPI `TestClient`.

**Done when:** all endpoints work and tests pass.

### Phase 4: Dashboard (professional, revenue-team oriented)
Use **Streamlit unless the human confirms in Phase 0 that someone on the team knows React**; only then consider adapting an existing React frontend that builds. Either way it must look professional: dark theme, consistent type and spacing, no raw JSON dumps. Include loading, empty and error states. Provide a **one-command start** for API plus dashboard (`scripts/start_all.bat`, documented in the README).

Layout, in priority order. **Items 1 to 5 are required; 6 and 7 are optional until 1 to 5 work.**
1. **Header:** route selector, departure-date picker, client airline (from config, shown not selectable unless config lists several), "data last updated" time, and a visible badge **"Demand is simulated"** linking to the list of assumptions.
2. **KPI cards:** market lowest fare, client average fare, client price index vs market median, number of client flights, number of flights flagged over- or under-priced.
3. **Market prices table:** all airlines for the selected date, sortable and filterable, client rows highlighted.
4. **Recommendations table:** client flights with current price, recommended price, action (up / down / hold), change %, flag (over / under / in line), and the plain-English reason. Buttons per row: **Accept / Edit / Reject** (writes to `/decisions`). **Export to CSV** button.
5. **Price chart:** price vs days-to-departure (with one scrape day) or price over scrape dates per flight (when multi-day data exists), with the client's flights highlighted against the rival band.
6. *(optional)* **Revenue simulation panel:** current vs recommended pricing, labelled *Simulated* (needs Phase 5).
7. *(optional)* **Model transparency page:** fare model metrics, feature importance, and the policy comparison table, with the limitations list.

🛑 **Checkpoint 2:** show the human the working end-to-end demo (Phases 1 to 4). Ask whether to continue to the simulator and RL.

### Phase 5: Demand simulator (documented assumptions)
Build only after Checkpoint 2 approval. `sim/demand.py`: for one flight, simulate daily bookings from departure minus N days to departure, where **N defaults to the flight's actual current days-to-departure** (scraped data reaches only about 30 days ahead; do not assume 45).
- Capacity per flight: config default (e.g. 150 seats, labelled an assumption).
- Daily arrivals: Poisson, rate rising as departure nears and on weekends.
- Purchase probability: logistic in `price / market_reference_price`, with a time-urgency term. Price sensitivity higher for leisure-like dates.
- **Competitor behaviour inside the simulator (state it explicitly):** rival prices follow the fare model's expected fare plus seeded noise. This is an assumption and must be documented.
- All parameters live in `config/config.yaml` with the ASSUMPTION comment (section 5). Seeded RNG for reproducibility.
- Unit tests: higher price gives fewer sales on average; capacity is never exceeded.
- Evaluate the rule-based policies in the simulator; make the best one the default served policy and fill in `expected_revenue` (labelled simulated) in `/recommend`.

### Phase 6: RL agent (stretch, only after explicit approval)
🛑 **Checkpoint 3: ask the human before starting.**
- `sim/env.py`: Gymnasium-style environment. **State:** days-to-departure bucket, seats-remaining bucket, own-price vs market-median ratio bucket, weekday. **Actions:** price change in {-10%, -5%, hold, +5%, +10%} per step, clipped to the guardrails. **Reward:** revenue earned in the step.
- Start with **tabular Q-learning** (easy to explain in the viva). Stable-Baselines3 DQN only if tabular is clearly too weak.
- `rl/evaluate.py`: at least 1,000 held-out simulated episodes, fixed seeds, per policy: mean revenue, load factor, std. Compare against: keep current price, match lowest, time-based rule, random, **and the best fixed price multiplier found by grid search in the simulator** (the strongest simple baseline).
- **Sensitivity test:** re-evaluate every policy with demand parameters perturbed (for example elasticity ±30%) and report whether RL's advantage survives.
- Plots and `reports/rl_results.md`. Apply hard rule 6.

### Phase 7: Polish
🛑 **Checkpoint 4 (brief):** confirm scope before polishing.
README (setup on Windows, how to run, architecture description, honest limitations), a 5-minute demo script from the revenue analyst's point of view, a short "viva Q&A" file (why LightGBM, why rules first, why tabular Q-learning if built, why simulated demand, why advisory not automatic, what we would do with real DCS data), and a full test run.

## 8. Honest limitations to state in the README
One scrape day gives a weak time signal. Demand is simulated. Foreign/connecting itineraries are excluded or handled separately. Prices are listings, not sales. Airline and baggage tier are confounded. The RL result (if built) applies to the simulator, not the real world. Scraped prices have been spot-checked on only a small sample.

## 9. Working agreement
- Small commits, one phase at a time; run tests before reporting.
- Stop only at the 🛑 checkpoints. After each phase give a short report: what changed, how to run it, test results, known issues, what comes next.
- Explain any new concept in 2 to 3 sentences, in plain language.
- If something is unclear or a decision changes scope, **ask**. Don't guess silently.
- Credit: if anything is reused from the MIT-licensed repo `Ratnesh-181998/Airline-ML-Dynamic-Pricing-System`, keep its licence and credit the author in the README. Do not copy its AWS components.
- Don't add features that are not in this spec without asking.
