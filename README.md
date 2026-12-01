# Airlinify

Airlinify is an AI course project for predicting listed fares on domestic Pakistani flights and recommending prices under simulated demand. The source workbooks cover one-way flights from Islamabad (ISB) to Karachi (KHI).

## V2 revenue pricing workspace

The v2 workspace serves PIA. It compares public listings, produces advisory prices, and records analyst decisions in a local SQLite audit log. Streamlit serves the workspace on port 8502 and FastAPI serves its API on port 8010. [Open the v2 workspace](http://127.0.0.1:8502)

For a fresh setup from Windows Command Prompt, open the project root and put the supplied fare workbooks in `data\raw\`. Put new scraper CSVs in `data\raw\scrapes\`. Use official CPython 3.12 x64 and the pinned Python packages.

```cmd
py -3.12 -VV
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
scripts\start_all.bat
```

If `py -3.12 -VV` points at a missing executable, use the installed Python 3.12 executable directly for the venv creation command. On this workstation, run `"D:\Program Files\python 3.12\python.exe" -m venv .venv`. For an existing `.venv`, verify it with `.venv\Scripts\python.exe -VV`, then run `scripts\start_all.bat`.

The startup command creates missing data, model, and Simulated policy artifacts and starts both services. Select **ISB → KHI** and **December 5, 2026** for a sample day. The overview links directly to market fares, the review queue, decision history, and Simulated revenue. In **Market Fares**, select a shaded PIA row to open its recommendation. Use **Find in Market Fares** to return to the matching flight and baggage option. In the review queue, enter your analyst name once to apply, override, or decline fares. Undo appends a Pending entry. Confirmed bulk apply covers pending holds or changes within the configured threshold, initially 3%. Download recommendations from the queue and filter or export saved decisions from **Decision history**. [V2 API docs](http://127.0.0.1:8010/docs)

The presentation walkthrough follows a PIA analyst from market comparison to a recorded decision. The viva guide covers the model, simulator, and deployment decisions. [Five-minute analyst demo](reports/demo_walkthrough.md) · [Viva Q&A](reports/viva_qa.md)

### Architecture

| Component | Role |
| --- | --- |
| `src/pricing/data` | Normalizes workbook and scraper listings into `data/processed/fares_long.csv`, preserving the scrape time, flight identity, and baggage class. |
| `src/pricing/models` | Trains the LightGBM listed-fare model and writes the forward-holdout metrics and model artifacts. |
| `src/pricing/recommend`, `src/pricing/sim`, and `src/pricing/rl` | Generate guardrailed advice, replay Simulated bookings, and compare pricing policies on later flights. The seat-factor rule leads the current study. |
| `src/pricing/api` and `dashboard/streamlit_app.py` | Serve the local API and the analyst screens. The dashboard reads market data and advisory quotes and sends explicit decisions to the API. |
| `src/pricing/audit` | Stores local recommendations, review decisions, and load readings in SQLite. |

The audit migration adds nullable `reason` and `supersedes_id` columns and an index in place. Prior decisions remain in the log. A subsequent decision for the same recommendation links to the previous record. The earlier React view remains available at port 8010 when its build is present.

```cmd
.venv\Scripts\python.exe scripts\run_pipeline.py
.venv\Scripts\python.exe scripts\train_fare.py
.venv\Scripts\python.exe -m pytest -q
```

The pipeline keeps timestamped listings in `data/processed/fares_long.csv` and prints ten prices for manual spot-checking. The workbook data currently spans seven unevenly sampled scrape dates. Time to departure remains confounded with the departure and scrape dates. A single scrape day gives an even weaker time signal. These are public listed fares. All ten prices sampled in Phase 7 matched their workbook cells. Live listings still need independent validation. Baggage and airline are intertwined. The fare model excludes foreign carriers, and the workbook lacks stop counts, so a domestic-carrier flag serves as a proxy for direct service. [Data quality](reports/data_quality.md) · [Fare model report](reports/fare_model.md)

The API uses Q-learning only if it beats every comparator on held-out flights at all three Simulated sensitivity settings. Otherwise it serves the best deterministic rule from the current study, the Phase 5 rule if the study has expired, or the index-to-median fallback if neither comparison is current. The fallback targets 98% of the comparable public domestic rival median, using the model estimate when rival listings are missing. Guardrails clip every advisory price. Use `min_price_pkr` for an optional expense-based minimum per seat. Existing recommendations and decisions are local to the configured client.

Demand and revenue are **simulated**. From each flight's latest eligible market scrape to departure, the simulator draws daily Poisson arrivals, increasing the rate as departure approaches and on weekends. A logistic purchase probability depends on urgency and the quote relative to the simulated rival median. The simulated rival prices are the model fare with seeded proportional Gaussian noise. Capacity defaults to 150 seats and can be overridden by airline or flight in `config/config.yaml`. No DCS loads have calibrated these assumptions. [V2 specification](PROJECT_SPEC.md)

Phase 5 compares four fixed quotes through departure. Phase 6 adds daily repricing and tunes a fixed price multiplier on separate flights. Phase 6.5 adds a guardrailed seat-factor rule and compares it with those policies on the held-out flights. **Simulation** explains the per-flight fixed-quote comparison and the held-out policy test, including departure seat factor and price sensitivity. The RL ranking describes these Simulated scenarios. Real-flight pricing performance requires validation with booking data. **Model & Data** explains fare prediction errors on reserved public listings. [Phase 6 results](reports/rl_results.md) · [Demand diagnostics](reports/seat_factor_curve.md) · [Phase 6.5 results](reports/seat_factor_variation.md)

Seat factor (load factor) is seats sold divided by capacity. Pace compares the reading with the assumed booking curve at the same lead time. In a flight's recommendation detail, use **Update actual load** to add a manual reading and immediately refresh its advice. The latest usable DCS or Manual reading wins. Scraper `seats_left` is shown as a weak hint. When actual load is unavailable, the app uses a flight-seeded demand level, weekends, configured peak dates, correlated daily booking shocks, and the flight's listed fare relative to the market. It uses the first representative quote as a proxy for earlier pricing. These assumptions are independent of the expected booking curve. Revenue and departure projections remain **Simulated** even when the opening load came from a real reading.

**Simulation scenario** in the sidebar or Simulation tab switches among Baseline, High variation, and Stress test. Each scenario uses the same seed with a different spread. The scenario's first estimate is stored per flight and demand profile so refreshes keep it stable. The scenarios explore the effect of hypothetical inputs. The **Recommendation behaviour** grid in Model & Data checks pricing logic and guardrails with controlled inputs around one observed market quote. Real-flight accuracy requires validation with actual bookings. [Scenario results and pace distribution](reports/seat_factor_variation.md) · [Behaviour test](reports/recommendation_behaviour.md)

The archive accepts `DCS LOAD` workbook cells and optional CSV fields `seats_sold`, `capacity`, `seat_factor`, `load_source`, `load_asof_ts`, and `seats_left`. A single workbook load without its own timestamp is attributed to the latest eligible snapshot header. Exact capacities can be entered under `simulator.capacity_by_airline` or `simulator.capacity_by_flight` using `ROUTE/flight_id`. A seat count without reported capacity uses the configured capacity and shows when the default 150-seat denominator is assumed. The optional `use_load_in_fare_model` flag is off by default and requires 200 distinct real training snapshots by default. [PIA flights needing capacity](reports/pia_capacity_needed.csv)

```cmd
.venv\Scripts\python.exe scripts\refresh_data.py
.venv\Scripts\python.exe scripts\refresh_data.py --retrain
.venv\Scripts\python.exe scripts\evaluate_simulator.py
.venv\Scripts\python.exe scripts\train_rl.py
.venv\Scripts\python.exe scripts\check_price_curve.py
.venv\Scripts\python.exe scripts\behaviour_test.py
```

The dashboard checks for new or changed workbooks and CSVs in both raw folders. **Reload data** in the sidebar or **Model & Data** imports pending files, shows the added row count, and trains the fare model if it differs from the updated archive. Matching files and model artifacts are reused. **Fresh** means the inputs have been processed and the model matches the archive. Run the policy evaluations separately to refresh their results. The archive migration keeps a pre–seat-factor CSV copy. SQLite stores scenario estimates in `scenario_openings` and keeps the prior load, recommendation and decision rows. `scripts\start_all.bat` builds missing scenario studies and uses the existing rule-based fallback if training is unavailable.

## Earlier Airlinify demos

The sections below document the v1 demos. On this workspace their Python environment is archived at `.venv-v1`, and the existing v1 model and frontend files remain available.

### Legacy app entry points

### Run the React dashboard

Build the dashboard once, then start FastAPI from the project root. FastAPI serves the dashboard and its JSON endpoints on the same address. Complete the Python setup, cleaning, and training below for a fresh checkout.

```powershell
npm.cmd --prefix frontend ci --ignore-scripts
npm.cmd --prefix frontend run build
.\.venv-v1\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

The dashboard opens on the sample Airblue flight below. Click **Estimate fare** to load the estimate and default simulated recommendation. The chart reads observed fares for the selected airline and baggage tier. Adjust a slider and click **Run simulation** to compare scenarios. [Open the React dashboard](http://127.0.0.1:8000)

For React development with FastAPI running on port 8000, use `npm.cmd --prefix frontend start`. The development server proxies JSON requests to FastAPI.

The React dashboard adapts the layout and styles from Ratnesh Kumar's Airline ML Dynamic Pricing System. [Original GitHub repository](https://github.com/Ratnesh-181998/Airline-ML-Dynamic-Pricing-System) · [License](frontend/LICENSE)

### Show the Streamlit demo

From the project root, run the command below and open the demo in your browser. The app reads the trained model and cleaned fares directly. For a fresh checkout, complete [setup](#setup), then [clean the data](#clean-the-fare-data) and [train the model](#train-and-evaluate-the-fare-model).

```powershell
.\.venv-v1\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

Try Airblue, 20 kg, departing **December 21, 2026 at 19:30 PKT**. Clear **Use current Pakistan time** and set the snapshot to **November 26, 2026 at 12:00 PKT**. The current model estimates **PKR 29,135**. Scroll to the observed-fare chart and the simulator, where the default assumptions recommend **PKR 25,185**. Change simulated capacity or elasticity to show how the recommendation responds. [Open the demo](http://127.0.0.1:8501)

### Connect a separate frontend

FastAPI is the backend for a separate UI. Start it from the project root, then use the interactive docs to test the same flight with `POST /predict` and `POST /recommend`. The first endpoint returns the listed fare estimate and range. The second returns a recommendation and simulated bookings and revenue. `GET /health` reports model readiness. [Interactive API docs](http://127.0.0.1:8000/docs)

```powershell
.\.venv-v1\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

## Setup

For the archived v1 demos, run these commands from the project root in Windows PowerShell with Python 3.13.

```powershell
py -3.13 -m venv .venv-v1
.\.venv-v1\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-v1\Scripts\python.exe -m pip check
```

Put `MASTER_FARES_TRACKER_ISB_KHI.xlsx` and `3 times.xlsx` in `data/raw/`. The second workbook's filename has a space. The project keeps Python code in `src/`, application code in `app/`, tests in `tests/`, generated data in `data/processed/`, and model artifacts in `models/`. Git ignores the local environment, data, and model artifacts.

## Clean the fare data

```powershell
.\.venv-v1\Scripts\python.exe -m src.clean
.\.venv-v1\Scripts\python.exe -m pytest -q tests\test_clean.py tests\test_api.py tests\test_recommend.py tests\test_rl.py
```

The cleaner reads each `.xlsx` file in `data/raw/` and writes `data/processed/fares.csv`. Use `--raw-dir` and `--output` to select other paths. Add new timestamped columns to an existing workbook or place another workbook in the raw directory. Each run keeps existing observations and adds new keys. Repeated source observations use the listed price when available during the first import. Conflicting listed prices for the same observation stop the import before it changes the CSV. To reprocess corrected snapshots from scratch, choose a new output path.

An observation is identified by route, flight ID, airline, fare tier, baggage tier, and snapshot ID. The flight ID combines the departure date and time with the flight code. The cleaner interprets the timezone-less workbook timestamps as Pakistan local time. Departure years are inferred from the earliest snapshot and nearby departure dates in each workbook. `days_to_departure` counts completed 24-hour periods, `hours_to_departure` retains fractional hours, and `day_of_week` starts at 0 for Monday. Fare cells with no price stay blank. Baggage tiers use kilograms such as `0kg` and `20kg`, while `fare_tier_name` preserves the airline's original option name.

The market flag uses carrier identity. SouthAir is domestic, based on the carrier's description, and unrecognized carrier names are recorded as `unknown`. [South Air](https://southair.com.pk/about-us)

## Train and evaluate the fare model

Generate the cleaned CSV first, then run the training command.

```powershell
.\.venv-v1\Scripts\python.exe -m src.train
```

The training command reads `data/processed/fares.csv` and uses domestic rows with listed prices. It holds out the latest 20% of distinct departure dates, rounded up. All observations for a flight go into the same partition, including its baggage options and repeated snapshots. The median baseline uses airline and baggage tier, with fallbacks to the airline median and then the overall training median.

LightGBM uses airline, baggage tier, departure weekday, departure hour, and hours to departure. The feature encoder and both models are fit on the earlier dates, and the models are evaluated on the same holdout fare rows.

| Partition | Departure dates (2026) | Listed fares | Flights |
| --- | --- | ---: | ---: |
| Training | Nov 21–Dec 19 | 13,520 | 383 |
| Holdout | Dec 20–Dec 27 | 2,131 | 117 |

| Model | MAE (PKR) | RMSE (PKR) | R² |
| --- | ---: | ---: | ---: |
| Median baseline | 4,279.24 | 4,962.57 | −0.9121 |
| LightGBM | 1,968.47 | 2,940.95 | 0.3285 |

The command saves the fitted LightGBM pipeline to `models/fare_model.joblib`, holdout permutation importance to `models/feature_importance.png`, and both models' predictions against listed fares to `models/predicted_vs_actual.png`. Use `--input` or `--output-dir` to select other paths.

The held-out fares were captured roughly 24 to 30 days before departure, within the same seven-day scrape window as training. Baggage tier and airline contributed most to holdout predictions in the permutation chart, and their association reflects which fare products each airline offers. The data cannot establish a causal effect of hours to departure or reveal demand, seats left, or whether an itinerary connects.

## Run the fare API

Run training once to create the model and its fare options and error data. Start the API from the project root.

```powershell
.\.venv-v1\Scripts\python.exe -m src.train
.\.venv-v1\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

In a second PowerShell window, check health and request an ISB → KHI fare.

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health'
$body = @{
    airline = 'Airblue'
    departure_date = '2026-12-21'
    departure_time = '19:30'
    baggage_tier = '20kg'
    snapshot = '2026-11-26T12:00:00'
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/predict' -ContentType 'application/json' -Body $body
```

`POST /predict` uses the airline and baggage combinations present in training. Enter the departure time in Pakistan local time. The optional `snapshot` accepts an ISO datetime with or without a UTC offset, a calendar date interpreted as local midnight, or `"today"`. Omitting `snapshot` also uses the current Pakistan time. Invalid inputs return HTTP 422. If the trained model is unavailable, the API returns HTTP 503. Restart the API after re-training to load the new artifact. [Local interactive API docs](http://127.0.0.1:8000/docs)

The response gives the predicted fare and lower and upper bounds in whole PKR, plus the effective snapshot timestamp. The range extends on each side by the 90th percentile of absolute errors on the Stage 2 holdout, rounded up. The lower endpoint is floored at zero. The current model uses PKR 4,852 on each side. Treat this as a rough range informed by the long-lead holdout.

Run the API test with `.\.venv-v1\Scripts\python.exe -m pytest -q tests/test_api.py`.

## Run the Streamlit app

After cleaning the workbooks and training the model, launch the app from the project root.

```powershell
.\.venv-v1\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

Select a domestic carrier and its baggage allowance, then set the departure date and time. The app defaults to the current Pakistan time. Clear the checkbox to enter a historical snapshot. It estimates the listed fare and shows the same range as the API.

The chart shows the observed median fare and middle 50% for each whole day to departure, using all available snapshots for the selected airline and baggage tier. Hover over the chart for the fare distribution and observation count. The app reads the cleaned CSV and trained model directly.

## Simulated price recommendation

The **Simulated price recommendation** section in Streamlit uses the Stage 2 fare estimate as the market reference. Its four sliders control a hypothetical booking opportunity. The workbook DCS values are placeholders, so the settings are scenario assumptions.

| Simulated assumption | Default | Meaning |
| --- | ---: | --- |
| Base demand | 160 | Expected bookings at the market reference with zero days remaining, before applying capacity |
| Price elasticity | 1.5 | Magnitude of the simulated demand response to a proportional price change |
| Capacity | 120 | Maximum bookings in the simulated opportunity |
| Lead-time decay per day | 0.02 | Positive values reduce simulated demand with more days remaining. Negative values increase it. |

```text
simulated_bookings = min(capacity, base_demand
                         * (price / market_reference)^(-elasticity)
                         * exp(-lead_time_decay * days_to_departure))
simulated_revenue = price * simulated_bookings
```

Days to departure include fractional days from the snapshot to departure. The optimizer evaluates each whole-PKR price from 50% to 150% of the market reference, using bounds rounded inward. It compares simulated revenue to the nearest paisa and breaks ties by closeness to the reference, then by the lower price. Displayed bookings are rounded to two decimals. Simulated revenue uses the unrounded booking estimate.

`POST /recommend` accepts the same flight fields as `POST /predict`. It also accepts an optional `simulated_demand` object. Omitted settings use the defaults above. The response marks the scenario as `"simulated": true` and reports the recommended price, simulated bookings, simulated revenue at both prices, and the search bounds.

With the API running, send a simulated scenario from PowerShell.

```powershell
$scenario = @{
    airline = 'Airblue'
    departure_date = '2026-12-21'
    departure_time = '19:30'
    baggage_tier = '20kg'
    snapshot = '2026-11-26T12:00:00'
    simulated_demand = @{
        base_demand = 160
        elasticity = 1.5
        capacity = 120
        lead_time_decay = 0.02
    }
}
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/recommend' -ContentType 'application/json' -Body ($scenario | ConvertTo-Json -Depth 3)
```

`simulate_demand` in `src/recommend.py` is the single replacement point for a demand estimate derived from usable DCS data. The optimizer evaluates whatever booking estimate that function supplies.

## Run the reinforcement learning simulation

After training the fare model, run this experiment from the project root.

```powershell
.\.venv-v1\Scripts\python.exe -m src.rl --airline Airblue --baggage-tier 20kg --departure-date 2026-12-21 --departure-time 19:30
```

The simulation assigns one price per day over a 14-day booking window. It fixes the fare model's estimate at the start of the window as the market reference. Daily base demand is the Stage 5 base demand divided by the number of booking days. The same elasticity and lead-time adjustment apply each day. The simulator stochastically rounds fractional expected bookings to whole seats, caps them at remaining inventory, and removes sold seats before the next decision.

Tabular Q-learning uses days remaining and simulated seats left as its state. Its price actions run from 50% to 150% of the market reference in 10-percentage-point steps, rounded to whole PKR within the Stage 5 bounds. The reward is simulated daily revenue. The agent uses a learning rate of 0.15, no discount, and epsilon-greedy exploration that declines to 0.05. Half the training episodes start with the full booking window and inventory. The other half start at randomly selected days and seat counts to give the table experience with different inventory levels.

The comparison uses the same simulated booking draws for each policy. The fixed policy charges the reference price each day. The Stage 5 policy reruns its whole-PKR search each day to maximize that day's simulated revenue. Q-learning selects prices using its learned estimate of revenue over the remaining window.

| Policy | Mean simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean simulated bookings |
| --- | ---: | ---: | ---: |
| Fixed model price | 3,041,040.00 | 0.00 | 120.00 |
| Stage 5 daily recommender | 1,577,980.24 | 5,852.40 | 120.00 |
| Tabular Q-learning | 3,164,228.49 | 51,462.42 | 120.00 |

The example uses a PKR 25,342 reference price, 30,000 training episodes with seed 42, and 1,000 evaluation episodes with seed 43. Use `--help` for the booking horizon, episode counts, and simulated demand settings. The ranking and revenue apply only to this simulator and scenario. The workbook contains listed fares and no usable DCS loads for validating demand or revenue.

## Workbook inspection

Both files have one sheet named `Sastaticket Data`. The columns, in order, are `Date`, `Departure`, `Airline`, `Flight Code`, `Tier Name`, `Baggage`, the timestamp headers below, and `DCS LOAD`. Departure dates use day and month text such as `22-Nov`. Snapshot headers include the year. Each sheet ends with a blank row and a merged footer reading `Route: ISB ➔ KHI   |   Type: One-Way`.

| Workbook | Sheet dimensions | Fare-option rows | Distinct flights | Departure dates (2026) | Merged ranges |
| --- | ---: | ---: | ---: | --- | --- |
| `MASTER_FARES_TRACKER_ISB_KHI.xlsx` | 1,529 × 20 | 1,526 | 476 | Nov 22–Dec 27 | 36 date blocks (first `A2:A9`), footer `A1529:D1529` |
| `3 times.xlsx` | 1,389 × 13 | 1,386 | 452 | Nov 21–Dec 22 | 32 date blocks (first `A2:A33`), footer `A1389:D1389` |

Flights are counted by departure date, departure time, and flight code. The two sheets share 356 flight keys and 1,126 fare-option keys using flight key, airline, tier name, and baggage. Their 19 snapshot timestamps are distinct. The earlier workbook contains 13 airline names, and the master contains five. Airblue, AirSial, Fly Jinnah, and PIA have 20 distinct flight codes across both workbooks and listed fares of PKR 22,050 to 79,573. SouthAir adds three flight codes with listed fares of PKR 21,780 to 26,700. Eight foreign carriers account for 175 of the earlier workbook's 1,386 fare-option rows. Their listed prices range from PKR 34,092 to 355,843.

| Workbook | Snapshot header | Fare cells with a listed price |
| --- | --- | ---: |
| `3 times.xlsx` | `10:15:06AM 11/21/2026` | 61 |
| `3 times.xlsx` | `10:20:48AM 11/21/2026` | 26 |
| `3 times.xlsx` | `11:11:58AM 11/21/2026` | 61 |
| `3 times.xlsx` | `11:21:59AM 11/21/2026` | 1,112 |
| `3 times.xlsx` | `02:54:23PM 11/21/2026` | 1,038 |
| `3 times.xlsx` | `01:00:42PM 11/22/2026` | 1,097 |
| Master | `05:10:06PM 11/22/2026` | 1,028 |
| Master | `01:39:10AM 11/23/2026` | 204 |
| Master | `04:27:49PM 11/23/2026` | 1,126 |
| Master | `08:50:47PM 11/23/2026` | 888 |
| Master | `10:24:26AM 11/24/2026` | 1,173 |
| Master | `07:59:47PM 11/24/2026` | 1,226 |
| Master | `08:57:27PM 11/24/2026` | 1,234 |
| Master | `11:12:05PM 11/24/2026` | 1,158 |
| Master | `02:16:10PM 11/25/2026` | 1,158 |
| Master | `09:54:27PM 11/25/2026` | 967 |
| Master | `11:02:01PM 11/26/2026` | 986 |
| Master | `11:14:21AM 11/27/2026` | 1,219 |
| Master | `08:54:31PM 11/27/2026` | 106 |

These sample rows show the first two fare cells.

| Workbook and row | Date cell | Departure | Airline | Flight Code | Tier Name | Baggage | First price | Second price | DCS LOAD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Master row 2 | `22-Nov` | `07:30 PM` | Airblue | PA-207 | Value | nil baggage | `PKR 22,050` | `-` | `-` |
| Master row 3 | empty | `08:50 PM` | Fly Jinnah | 9P-675 | Basic | nil baggage | `PKR 38,958` | `-` | `-` |
| `3 times.xlsx` row 2 | `21-Nov` | `02:00 PM` | Fly Jinnah | 9P-681 | Basic | nil baggage | `PKR 43,531` | `-` | `-` |
| `3 times.xlsx` row 3 | empty | `04:05 PM` | Fly Jinnah | 9P-673 | Basic | nil baggage | `PKR 36,892` | `-` | `-` |

The master also contains one fare cell marked `Scrapper failed` and 42 priced cells whose snapshot is later than the recorded departure. The snapshot counts above include those 42 prices. Both DCS columns contain only `-`, `Skipped`, and `N/A`.

## Data and modeling limits

- Use dashes, blanks and scrape failures as missing values. Exclude post-departure observations. Keep the snapshot timestamp on every long-format row so new scrape days can be added.
- The workbooks cover seven scrape dates with uneven coverage. Lead time is entangled with departure and scrape dates, so model results cannot establish its causal effect on fares.
- Separate domestic and foreign carriers and model domestic first. The workbook provides no stop counts or itinerary details.
- Split by flight or departure date to keep related observations together. Reserve flight code for identifying and joining flights.
- Use baggage allowance as the common fare tier and account for its overlap with airline-specific fare products.
- The prices are listings. The DCS placeholders give no information about sales, demand or seats left. Any future recommender will estimate revenue under simulated demand.
