# Airlinify: advisory fare pricing for an airline revenue team

AI course project. Team: Sabeeh Ahmad (554151), Aayan Siddiqui (570014), Shivam Kumar (555585).
Repository: https://github.com/aayansidd/Airlinify
Video: link to be added after upload

## Summary

Airlinify is a B2B pricing-intelligence tool for one client airline, **PIA**, on the **Islamabad (ISB) to Karachi (KHI)** route.

- It loads public fare listings scraped from Sastaticket and estimates a market reference fare.
- For each PIA flight it shows how the current fare sits against rival listings and proposes an **advisory** price with a plain-English reason.
- The proposal is kept inside price guardrails. An analyst accepts, edits or rejects it, and every decision goes to an audit log.

There is no real booking data, so **all demand, seat-factor and revenue figures are Simulated** by a documented, seeded simulator.

Every number in this README comes from [docs/NUMBERS.md](docs/NUMBERS.md), which is generated from the current artifacts.

## Problem and users

- **Primary user: a PIA revenue or pricing analyst.** Their questions: where are we priced against rivals today, which flights look over- or under-priced, and what should change and why?
- **Secondary user: a revenue manager.** They need a summary view, a record of what was recommended and decided, and confidence that guardrails hold.
- **Why advisory:** pricing needs context the data does not have, such as promotions, inventory and strategy. So nothing is published automatically.
- **Ethics:** the tool uses only public rival listings plus the client's own data. It never shares one airline's private data with another or coordinates prices.

## AI techniques and why

| Technique | Where | Why this choice | Outcome |
| --- | --- | --- | --- |
| Supervised regression: median baselines vs **LightGBM** gradient boosting | `src/pricing/models/fare_model.py` | Market reference fare from airline, baggage, lead time, weekday and departure hour. Simple baselines first, then a model that can learn interactions | LightGBM **lost** to the airline x baggage x lead-time median (holdout MAE 3,441 vs 2,686 PKR), so the **median is served** |
| Rule-based pricing (seat factor and booking pace, with guardrails) | `src/pricing/recommend/seat_factor.py` | Explainable, auditable and easy to defend; it works without learned demand | Served in the baseline scenario; details in [docs/PRICING_RULE.md](docs/PRICING_RULE.md) |
| **Simulation**: seeded Poisson arrivals and logistic purchase choice | `src/pricing/sim/` | No sales data exists, so policies can only be compared in a documented, labelled simulator | Every parameter is marked `ASSUMPTION` in `config/config.yaml` |
| **Tabular Q-learning** (reinforcement learning) | `src/pricing/rl/qlearn.py`, `src/pricing/sim/env.py` | Sequential pricing with an inspectable value table (3,150 states x 5 price moves) | **Not served.** It must beat every comparator at all three price sensitivities, but it ties the random control (−636 PKR, SE 13,217) |

## Data source and licence

- **Source:** public fare listings from Sastaticket (sastaticket.pk), ISB to KHI, one-way. They were collected by the team for coursework in three workbooks in `data/raw/`. See [data/raw/README.md](data/raw/README.md) for each file's scrape days and row counts.
- **Terms:** academic use only. The data has no open licence and no ownership is claimed. The files are included only so results can be reproduced, and they will be removed on request. The repository's MIT licence covers the code, not this data.
- **Size:** 89,740 observations, 987 flights, 20 scrape days (41 timestamps), departures from 2026-11-21 to 2027-01-12. 34,461 observations carry a listed price.
- **What the data doesn't contain:**
  - The `DCS LOAD` column holds no real load data; it is only `-`, `Skipped` or `N/A`.
  - No airline supplied private data.
  - The collector is not in this repository.

## Architecture

![Pipeline](reports/figures/pipeline.png)

| Component | Role |
| --- | --- |
| `src/pricing/data` | Loads the wide workbooks and scraper CSVs into one long table (`data/processed/fares_long.csv`). It treats `-` as missing (never zero), drops post-departure rows, flags outliers and dedupes, so loading twice adds nothing. |
| `src/pricing/models` | Fare model: two median baselines and LightGBM, with a split by flight plus later-departure and later-scrape holdouts. The model with the lowest holdout MAE is served. |
| `src/pricing/recommend` | Market snapshot, the four baseline rules, the served seat-factor rule, guardrails (0.7x to 1.5x the expected fare) and plain-English reasons. |
| `src/pricing/sim`, `src/pricing/rl` | The Simulated demand model, the Gymnasium-style environment, the policy study, tabular Q-learning, and the gate that serves Q-learning only if it beats every rule. |
| `src/pricing/api` | FastAPI on port 8010: `/market-prices`, `/competitors`, `/recommend`, `/decisions`, `/model-info`, `/data-info` and more. Every error is a 4xx with a message. |
| `src/pricing/audit` | SQLite audit log of recommendations, decisions (with undo and revision links) and load readings. Demo mode uses a separate database. |
| `dashboard/streamlit_app.py` | Streamlit dashboard on port 8502, in five tabs: Overview, Market Fares, Recommendations, Simulation, Model & Data. |

`src/clean.py`, `src/predict.py` and `src/features.py` are kept from the first prototype because the v2 code imports their price and date parsing and the Pakistan time zone.

## Results

All figures below come from [docs/NUMBERS.md](docs/NUMBERS.md). The policy results are Simulated.

**Fare model** (holdout of 1,749 fares from 108 flights; departures from 2027-01-05, scrapes from 2026-12-12):

| Model | MAE (PKR) | RMSE (PKR) | MAPE |
| --- | ---: | ---: | ---: |
| Median by airline and baggage | 3,329 | 4,397 | 10.8% |
| **Median by airline, baggage and lead time (served)** | **2,686** | 3,461 | 9.2% |
| LightGBM | 3,441 | 4,223 | 11.9% |

![Fare-model MAE](reports/figures/fare_model_mae.png)

**Pricing policies** (Simulated, baseline scenario, configured demand; 1,000 matched episodes on 23 held-out flights):

| Policy | Mean Simulated revenue (PKR) | SE |
| --- | ---: | ---: |
| **Seat factor (served)** | 3,397,712 | 19,048 |
| Time-based | 3,294,564 | 20,979 |
| Index to median | 3,224,318 | 20,496 |
| Match lowest | 3,125,165 | 20,178 |
| Keep current | 2,893,628 | 21,772 |
| Random control | 2,868,577 | 22,162 |
| Q-learning | 2,867,940 | 20,864 |
| Flat multiplier, tuned (0.90x) | 2,604,225 | 19,594 |

![Policy revenue](reports/figures/policy_revenue.png)

- **Seat factor vs time-based (paired, same simulated markets):** +103,148 PKR per episode, 95% interval 93,854 to 112,443. Seat factor wins 16 of 23 flights.
- **Hindsight flat 1.25x price:** 3,384,426 PKR, a **statistical tie** with seat factor (−13,286 PKR, 95% interval −31,987 to 5,414). This bound uses held-out data.
- **Stress-test scenario:** time-based beats seat factor (−24,328 PKR, paired SE 7,040), so time-based is served there.

**Demand-level sensitivity** (Simulated, baseline scenario; only the booking arrival rate is scaled):

| Arrival rate | Winner | Seat factor's rank (of 8) |
| --- | --- | ---: |
| Configured (x1) | Seat factor | 1 |
| Half (x0.5) | Match lowest | 3 |
| Quarter (x0.25) | Keep current | 6 |

![Demand sensitivity](reports/figures/demand_sensitivity.png)

The ranking depends on the assumed demand level; at the configured level nearly every flight sells out, so the policy that charges the most wins; only real load data can choose the right level.

How the served rule reacts to pace, seat factor and market position:

![Behaviour heatmap](reports/figures/behaviour_heatmap.png)

## Analysis

**Successes**
- **Leakage-safe evaluation.** Flights never appear in both training and test. The holdout uses later departures *and* later scrapes, the split stops if a flight ID overlaps, and flight code is never a feature.
- **Honest model selection.** The served fare model is chosen by holdout error, and the simpler model won.
- **RL gate.** Q-learning would only be served if it beat every rule in all settings. The gate is implemented and tested, and it correctly refuses.
- **Reproducibility.** The studies use fixed seeds and depend only on the committed raw data and config. A fresh clone rebuilds everything with one command and reproduces [docs/NUMBERS.md](docs/NUMBERS.md) exactly.
- **Safe advice.**
  - Guardrails hold on every probe.
  - Bulk apply is confirmed, limited to 3% changes and atomic.
  - Every decision is logged and linked to the record it supersedes.

**Failures**
- **LightGBM lost to a median baseline** (3,441 against 2,686 PKR MAE). The holdout is small and homogeneous: 2 scrape days, departures 22 to 30 days out. The features also miss what moves fares between November and January. A one-off residual-LightGBM experiment also failed.
- **Q-learning learned almost nothing useful for the test flights.**
  - Training flights had at most 11 days left at their first quote (median 0.9), while held-out flights had 22.7 to 30.1.
  - So 88.9% of held-out decisions hit states the table never saw, and it holds 95.1% of the time.
  - This is a train/test lead-time mismatch from the forward-date split, not a coding bug.

  ![Q-learning training](reports/figures/q_learning_training_curve.png)
- **The seat-factor win is fragile.**
  - It ties a hindsight flat price, loses the stress test, and loses at lower demand.
  - It is the best of our explainable rules only under the configured assumptions.

**Limitations:** see [docs/LIMITATIONS.md](docs/LIMITATIONS.md). In short:
- demand is simulated and no real load data exists;
- the evaluation is partly circular;
- one route, one client and 20 scrape days;
- foreign and connecting itineraries are excluded;
- prices are listings, not sales, and have not been verified against the live site; a 20-row check sheet is provided in `reports/spot_check_sheet.csv` (see [docs/SPOT_CHECK.md](docs/SPOT_CHECK.md)), so treat price accuracy as unverified;
- the fare model cannot use seat factor until 200 real load snapshots exist.

**Improvements**
- Calibrate demand with DCS loads, and compare policies over a range of demand levels.
- Train Q-learning on episodes that match the test lead times.
- Select models on a separate validation window.
- Skip bad cells instead of whole workbooks.

## Quick start

Windows, official **CPython 3.12 (64-bit)**. From the project root, in Command Prompt:

```cmd
scripts\setup_and_run.bat
```

The command runs these steps in order:
1. Creates `.venv`.
2. Installs the pinned `requirements.txt`. **The first `pip install` takes about 3 to 4 minutes.**
3. Loads the committed raw data.
4. Trains the fare model.
5. Builds the Simulated policy study, the uncertainty replay and the demand sensitivity. Steps 3 to 5 take about 1 to 2 minutes.
6. Starts the API (http://127.0.0.1:8010/docs) and the dashboard (http://127.0.0.1:8502).

Press `Ctrl+C` to stop. Later runs skip anything that is already current.

If `py -3.12` is not available, point the script at Python 3.12 directly:

```cmd
set AIRLINIFY_PYTHON=C:\path\to\python312\python.exe
scripts\setup_and_run.bat
```

To restart later without reinstalling, run `scripts\start_all.bat`.

**Adding new data**
1. Put new workbooks in `data/raw/`, or scraper CSVs in `data/raw/scrapes/`. Files that are already loaded are skipped, so rows are never duplicated.
2. Reload the data and retrain the fare model:

   ```cmd
   .venv\Scripts\python.exe scripts\refresh_data.py --retrain
   ```

3. Rebuild the policy study. The bootstrap reruns every stale step: the rule evaluation, `train_rl.py`, the uncertainty replay and the demand sensitivity.

   ```cmd
   .venv\Scripts\python.exe scripts\bootstrap.py
   ```

4. Restart the API and dashboard: close the window, then run `scripts\start_all.bat`. A running API cannot load a retrained model. The yellow "stored policy study does not match" banner explains why the study must be rebuilt (see Troubleshooting).
5. Regenerate the numbers and figures:

   ```cmd
   .venv\Scripts\python.exe scripts\make_numbers.py
   .venv\Scripts\python.exe scripts\make_figures.py
   ```

## Running the tests

```cmd
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe scripts\make_numbers.py --check
.venv\Scripts\python.exe scripts\submission_check.py
```

- The suite has 65 tests and runs in a few seconds. It covers data loading, the leakage-safe split, served-model selection, the API workflow and audit log, simulator invariants, the RL environment and gate, source labels, demo safety, reproducibility and the NUMBERS check.
- `make_numbers.py --check` fails if `docs/NUMBERS.md` no longer matches the artifacts.
- `submission_check.py` prints PASS, FAIL or SKIP for each submission requirement.

## Demo walkthrough

Start demo mode with `scripts\start_demo.bat`. It does three things:
- empties the separate demo database;
- checks that the three demo flights reproduce, refusing to start if not;
- starts the app.

The real audit log is never touched.

Demo flights (10 January 2027, Simulated seat factors):

| Flight | Current price | Recommended | Pace |
| --- | ---: | ---: | --- |
| **A**, PK-369 at 16:30 | PKR 29,746 | PKR 28,556 (−4.00%) | Behind |
| **B**, PK-301 at 10:00 | PKR 24,736 | PKR 27,364 (+10.62%) | Ahead |
| **C**, PK-309 at 19:00 | PKR 29,746 | Hold | On pace |

- **Click-by-click script:** [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).
- **Terminal demo** (one success and two expected failures, a guardrail block and a 404): `.venv\Scripts\python.exe scripts\demo_terminal.py`.
- **Reset between takes:** `scripts\reset_demo.bat`.
- **Recording checklist:** [docs/VIDEO_SCRIPT.md](docs/VIDEO_SCRIPT.md).

## Project structure

```
config/config.yaml        client airline, guardrails, simulator assumptions (marked ASSUMPTION)
dashboard/                Streamlit dashboard (streamlit_app.py, workspace.css)
data/raw/                 committed Sastaticket workbooks (+ scrapes/ for CSVs); data/processed/ is rebuilt
docs/                     NUMBERS.md, PRICING_RULE.md, LIMITATIONS.md, DEMO_SCRIPT.md, VIDEO_SCRIPT.md,
                          SPOT_CHECK.md, CONTRIBUTIONS.md, demo_cases.json
models/                   rebuilt by the bootstrap (fare model, policy studies, Q-tables); not committed
reports/                  data quality, fare model, policy studies, viva Q&A, spot-check sheet, figures/
reports/archive/          superseded results and the internal pre-hardening audit (not current)
scripts/                  setup_and_run.bat, bootstrap.py, start_all.bat, start_demo.bat, reset_demo.bat,
                          demo_cases.py, demo_terminal.py, refresh_data.py, train_fare.py, train_rl.py,
                          evaluate_simulator.py, policy_uncertainty.py, demand_sensitivity.py,
                          make_numbers.py, make_figures.py, make_spot_check.py, behaviour_test.py,
                          submission_check.py
src/pricing/              data, models, recommend, sim, rl, api, audit
src/clean.py, predict.py, features.py   parsing helpers from the first prototype, imported by v2
tests/                    pytest suite
AGENTS.md, CLAUDE.md, PROJECT_SPEC.md   the project specification used to guide the work
```

## Team and contributions

Each member commits their own row under their own name.

| Member | Reg. number | Role and modules |
| --- | --- | --- |
| Sabeeh Ahmad | 554151 | Pricing rule and guardrails, demand simulator and policy comparison, README, docs and viva Q&A |
| Aayan Siddiqui | 570014 | Data collection and cleaning, fare model |
| Shivam Kumar | 555585 | API and audit log, dashboard and demo scripts, Q-learning |

Details and module owners: [docs/CONTRIBUTIONS.md](docs/CONTRIBUTIONS.md).

## Credits and references

**Data**
- Sastaticket public fare listings (sastaticket.pk), academic use only, as described above.

**Libraries** (versions pinned in `requirements.txt`)
- pandas, NumPy and SciPy for data handling and statistics.
- scikit-learn (Pedregosa et al., 2011, *JMLR* 12) for the pipeline and metrics.
- LightGBM (Ke et al., 2017, "LightGBM: A Highly Efficient Gradient Boosting Decision Tree", *NeurIPS*).
- FastAPI, Pydantic and Uvicorn for the API, and Streamlit for the dashboard.
- openpyxl for workbook reading, Matplotlib for figures, PyYAML for config, filelock, httpx and pytest.

**Methods**
- Q-learning: Watkins and Dayan (1992), "Q-learning", *Machine Learning* 8. Sutton and Barto (2018), *Reinforcement Learning: An Introduction*, 2nd ed.
- Gymnasium-style environment interface, Farama Foundation.

**Outside code**
- An earlier, removed React prototype (`frontend/`) adapted its layout from Ratnesh Kumar's MIT-licensed [Airline-ML-Dynamic-Pricing-System](https://github.com/Ratnesh-181998/Airline-ML-Dynamic-Pricing-System).
- Nothing from that repository remains in the final tree except a few generic CSS declarations; the repository served only as a reference.
- The rest of the code was written for this project.

## Academic integrity statement

- This repository is the team's own work for the AI course.
- All outside data, libraries, methods and reference code are credited above.
- The fare data is public, collected for coursework, and used only for academic purposes.
- **AI assistance:** AI coding assistants were used during development, guided by the specification in `AGENTS.md` / `CLAUDE.md`. The team reviewed, tested and is responsible for all code and results. `[AI USE: team to confirm which assistants were used and for which parts]`.
- Each member can explain the whole pipeline, from data and model to rules, simulator, RL, API and dashboard, and the limitations in [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

## Troubleshooting

- **Yellow banner "The stored policy study does not match the current data or fare model":** the data or fare model changed after the policy study was built. Until you rebuild, the app serves the fallback `market_index` rule and the Simulation tab is out of date. Fix it with `.venv\Scripts\python.exe scripts\bootstrap.py`, then restart with `scripts\start_all.bat`.
- **`py -3.12` not found:** install CPython 3.12 x64 from python.org, or `set AIRLINIFY_PYTHON=...\python.exe` before running `scripts\setup_and_run.bat`.
- **The first install is slow:** the first `pip install` takes about 3 to 4 minutes. Later runs reuse `.venv`.
- **"Port 8010 or 8502 is already in use":** an earlier copy is still running. Close its window. If the window is gone, find the process with `netstat -ano | findstr :8010`, then stop it with `taskkill /PID <pid>`.
- **The demo flights do not reproduce:** a manual load reading or old decisions are in the demo database. Run `scripts\reset_demo.bat`. Never use **Update actual load** on flights A, B or C during a demo.
- **"Raw files waiting to import" after a git checkout:** git updated the file times. Click **Reload data**; it adds 0 rows when the content is unchanged.
- **Prices look old after adding a file:** follow "Adding new data" above.
