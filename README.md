# Airlinify

Airlinify is an AI course project for predicting listed fares on domestic Pakistani flights and recommending prices under simulated demand. The source workbooks cover one-way flights from Islamabad (ISB) to Karachi (KHI).

## How to run (step by step)

All commands are for Windows Command Prompt (cmd) and start from the project root (the folder containing `README.md`).

**1. Check Python.** You need official CPython 3.12 (64-bit).

```cmd
py -3.12 -VV
```

**2. Create the virtual environment (first time only).**

```cmd
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**3. Put the fare data in place.** Copy the Sastaticket workbooks (`.xlsx`) into `data\raw\`. Scraper CSVs go into `data\raw\scrapes\`. Files already loaded are skipped, so re-running never duplicates rows.

**4. Start everything with one command.**

```cmd
scripts\start_all.bat
```

On the first run this cleans the data, trains the fare model and builds the simulated pricing policies, which takes a few minutes. Later runs start in seconds. Leave the window open while you demo.

**5. Open the dashboard.**

- Dashboard: http://127.0.0.1:8502
- API docs: http://127.0.0.1:8010/docs

Pick **ISB to KHI** and a departure date such as **5 December 2026**. The five tabs are Overview, Market Fares, Recommendations, Simulation, and Model & Data. A walkthrough is in [reports/demo_walkthrough.md](reports/demo_walkthrough.md).

**6. Stop.** Press `Ctrl+C` in the start window. Both services shut down.

### Adding new data later

1. Copy the new `.xlsx` into `data\raw\` (or a CSV into `data\raw\scrapes\`).
2. Reload the data and retrain the fare model:

```cmd
.venv\Scripts\python.exe scripts\refresh_data.py --retrain
```

3. Rebuild the simulated pricing policies. This step is required, not optional. A stored policy study is tied to the data and fare model it was built on, so after new data the API ignores it and falls back to the default `market_index` rule until you rebuild:

```cmd
.venv\Scripts\python.exe scripts\evaluate_simulator.py
.venv\Scripts\python.exe scripts\train_rl.py
```

4. Restart the API and dashboard (close the start window, then run `scripts\start_all.bat`). A running API cannot load a retrained model.

### Run the tests

```cmd
.venv\Scripts\python.exe -m pytest -q
```

### Troubleshooting

- **"Port 8010 or 8502 is already in use":** an earlier copy is still running. Close its window, or run `taskkill /F /IM python.exe` if nothing else is using Python.
- **`py -3.12` not found:** install Python 3.12 from python.org, or call its `python.exe` directly to create the venv.
- **Yellow banner "The stored policy study does not match the current data":** the data or fare model changed after the policy study was built. Run the two commands in step 3 of "Adding new data later". Until then the app serves the fallback `market_index` rule, and the Simulation tab shows out-of-date results.
- **Prices look old after adding a file:** run the refresh command in step 2 of "Adding new data later".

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

The startup command creates missing data, model, and Simulated policy artifacts and starts both services. Select **ISB â†’ KHI** and **December 5, 2026** for a sample day. The overview links directly to market fares, the review queue, decision history, and Simulated revenue. In **Market Fares**, select a shaded PIA row to open its recommendation. Use **Find in Market Fares** to return to the matching flight and baggage option. In the review queue, enter your analyst name once to apply, override, or decline fares. Undo appends a Pending entry. Confirmed bulk apply covers pending holds or changes within the configured threshold, initially 3%. Download recommendations from the queue and filter or export saved decisions from **Decision history**. [V2 API docs](http://127.0.0.1:8010/docs)

The presentation walkthrough follows a PIA analyst from market comparison to a recorded decision. The viva guide covers the model, simulator, and deployment decisions. [Five-minute analyst demo](reports/demo_walkthrough.md) Â· [Viva Q&A](reports/viva_qa.md)

### Architecture

| Component | Role |
| --- | --- |
| `src/pricing/data` | Normalizes workbook and scraper listings into `data/processed/fares_long.csv`, preserving the scrape time, flight identity, and baggage class. |
| `src/pricing/models` | Trains the median baselines and LightGBM, serves whichever has the lowest holdout MAE (currently the airline x baggage x lead-time median), and writes the holdout metrics and model artifacts. |
| `src/pricing/recommend`, `src/pricing/sim`, and `src/pricing/rl` | Generate guardrailed advice, replay Simulated bookings, and compare pricing policies on later flights. The seat-factor rule leads the current study. |
| `src/pricing/api` and `dashboard/streamlit_app.py` | Serve the local API and the analyst screens. The dashboard reads market data and advisory quotes and sends explicit decisions to the API. |
| `src/pricing/audit` | Stores local recommendations, review decisions, and load readings in SQLite. |

The audit migration adds nullable `reason` and `supersedes_id` columns and an index in place. Prior decisions remain in the log. A subsequent decision for the same recommendation links to the previous record.

```cmd
.venv\Scripts\python.exe scripts\run_pipeline.py
.venv\Scripts\python.exe scripts\train_fare.py
.venv\Scripts\python.exe -m pytest -q
```

The pipeline keeps timestamped listings in `data/processed/fares_long.csv` and prints ten prices for manual spot-checking. The workbook data currently spans seven unevenly sampled scrape dates. Time to departure remains confounded with the departure and scrape dates. A single scrape day gives an even weaker time signal. These are public listed fares. All ten prices sampled in Phase 7 matched their workbook cells. Live listings still need independent validation. Baggage and airline are intertwined. The fare model excludes foreign carriers, and the workbook lacks stop counts, so a domestic-carrier flag serves as a proxy for direct service. [Data quality](reports/data_quality.md) Â· [Fare model report](reports/fare_model.md)

The API uses Q-learning only if it beats every comparator on held-out flights at all three Simulated sensitivity settings. Otherwise it serves the best deterministic rule from the current study, the Phase 5 rule if the study has expired, or the index-to-median fallback if neither comparison is current. The fallback targets 98% of the comparable public domestic rival median, using the model estimate when rival listings are missing. Guardrails clip every advisory price. Use `min_price_pkr` for an optional expense-based minimum per seat. Existing recommendations and decisions are local to the configured client.

Demand and revenue are **simulated**. From each flight's latest eligible market scrape to departure, the simulator draws daily Poisson arrivals, increasing the rate as departure approaches and on weekends. A logistic purchase probability depends on urgency and the quote relative to the simulated rival median. The simulated rival prices are the model fare with seeded proportional Gaussian noise. Capacity defaults to 150 seats and can be overridden by airline or flight in `config/config.yaml`. No DCS loads have calibrated these assumptions. [V2 specification](PROJECT_SPEC.md)

Phase 5 compares four fixed quotes through departure. Phase 6 adds daily repricing and tunes a fixed price multiplier on separate flights. Phase 6.5 adds a guardrailed seat-factor rule and compares it with those policies on the held-out flights. **Simulation** explains the per-flight fixed-quote comparison and the held-out policy test, including departure seat factor and price sensitivity. The RL ranking describes these Simulated scenarios. Real-flight pricing performance requires validation with booking data. **Model & Data** explains fare prediction errors on reserved public listings. [Current policy results](reports/seat_factor_variation.md) | [Archived earlier results, superseded](reports/archive/README.md)

Seat factor (load factor) is seats sold divided by capacity. Pace compares the reading with the assumed booking curve at the same lead time. In a flight's recommendation detail, use **Update actual load** to add a manual reading and immediately refresh its advice. The latest usable DCS or Manual reading wins. Scraper `seats_left` is shown as a weak hint. When actual load is unavailable, the app uses a flight-seeded demand level, weekends, configured peak dates, correlated daily booking shocks, and the flight's listed fare relative to the market. It uses the first representative quote as a proxy for earlier pricing. These assumptions are independent of the expected booking curve. Revenue and departure projections remain **Simulated** even when the opening load came from a real reading.

**Simulation scenario** in the sidebar or Simulation tab switches among Baseline, High variation, and Stress test. Each scenario uses the same seed with a different spread. The scenario's first estimate is stored per flight and demand profile so refreshes keep it stable. The scenarios explore the effect of hypothetical inputs. The **Recommendation behaviour** grid in Model & Data checks pricing logic and guardrails with controlled inputs around one observed market quote. Real-flight accuracy requires validation with actual bookings. [Scenario results and pace distribution](reports/seat_factor_variation.md) Â· [Behaviour test](reports/recommendation_behaviour.md)

The archive accepts `DCS LOAD` workbook cells and optional CSV fields `seats_sold`, `capacity`, `seat_factor`, `load_source`, `load_asof_ts`, and `seats_left`. A single workbook load without its own timestamp is attributed to the latest eligible snapshot header. Exact capacities can be entered under `simulator.capacity_by_airline` or `simulator.capacity_by_flight` using `ROUTE/flight_id`. A seat count without reported capacity uses the configured capacity and shows when the default 150-seat denominator is assumed. The optional `use_load_in_fare_model` flag is off by default and requires 200 distinct real training snapshots by default. [PIA flights needing capacity](reports/pia_capacity_needed.csv)

```cmd
.venv\Scripts\python.exe scripts\refresh_data.py
.venv\Scripts\python.exe scripts\refresh_data.py --retrain
.venv\Scripts\python.exe scripts\evaluate_simulator.py
.venv\Scripts\python.exe scripts\train_rl.py
.venv\Scripts\python.exe scripts\check_price_curve.py
.venv\Scripts\python.exe scripts\behaviour_test.py
```

The dashboard checks for new or changed workbooks and CSVs in both raw folders. **Reload data** in the sidebar or **Model & Data** imports pending files, shows the added row count, and trains the fare model if it differs from the updated archive. Matching files and model artifacts are reused. **Fresh** means the inputs have been processed and the model matches the archive. Run the policy evaluations separately to refresh their results. The archive migration keeps a preâ€“seat-factor CSV copy. SQLite stores scenario estimates in `scenario_openings` and keeps the prior load, recommendation and decision rows. `scripts\start_all.bat` builds missing scenario studies and uses the existing rule-based fallback if training is unavailable.

## Workbook inspection

Both files have one sheet named `Sastaticket Data`. The columns, in order, are `Date`, `Departure`, `Airline`, `Flight Code`, `Tier Name`, `Baggage`, the timestamp headers below, and `DCS LOAD`. Departure dates use day and month text such as `22-Nov`. Snapshot headers include the year. Each sheet ends with a blank row and a merged footer reading `Route: ISB âž” KHI   |   Type: One-Way`.

| Workbook | Sheet dimensions | Fare-option rows | Distinct flights | Departure dates (2026) | Merged ranges |
| --- | ---: | ---: | ---: | --- | --- |
| `MASTER_FARES_TRACKER_ISB_KHI.xlsx` | 1,529 Ã— 20 | 1,526 | 476 | Nov 22â€“Dec 27 | 36 date blocks (first `A2:A9`), footer `A1529:D1529` |
| `3 times.xlsx` | 1,389 Ã— 13 | 1,386 | 452 | Nov 21â€“Dec 22 | 32 date blocks (first `A2:A33`), footer `A1389:D1389` |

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
