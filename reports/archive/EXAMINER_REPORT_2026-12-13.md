# Examiner report: Airlinify

Audit date: 13 December 2026. Auditor role: examiner for the AI course project (Dr. Sohail Iqbal). Mode: read-only. All tests ran in a fresh clone at `%TEMP%\airlinify_audit` (Windows 11, PowerShell, official CPython 3.12.0 x64). The audited commit is **`20c1a60`**, the current `HEAD` on `main`. That commit is what a teacher would clone. The main working tree has 42 uncommitted changes (new scripts, deletions). Those changes are not part of the submission and are graded as absent unless stated.

Verdict key: **PASS**, **PASS WITH NOTES**, **FAIL**, **NOT CHECKABLE** (needs a human).

---

## 1. Executive summary

| Deliverable | Weight | Estimate as of today | Projected if the BLOCKER fixes are done | Confidence |
| --- | ---: | ---: | ---: | --- |
| Presentation (10 slides) | 50 | **0** (no deck exists) | 34 to 40 | Low: the deck does not exist yet |
| Video (5 to 8 min) | 30 | **0** (not recorded) | 20 to 25 | Low: depends on recording quality and all members speaking |
| GitHub repository | 20 | **11** | 16 to 18 | Medium-high: measured directly |
| **Total** | 100 | **11** | **70 to 83** | |

The engineering is strong: about 2,700 statements of tested Python, a reproducible one-command build, leakage-aware evaluation, and an honest negative result for both LightGBM and Q-learning. Nearly all of the missing marks come from deliverables and documentation, not from the AI work.

**The three things most likely to lose marks**

1. **The slides and video do not exist, and the committed README lacks the required sections.** The repo has no team names, reg numbers, contributions, references, credits, integrity statement, results or analysis section. Together these carry 80 of the 100 marks.
2. **The tracked reports contradict the current results.** Examples: `reports/viva_qa.md` says LightGBM beat the baseline (PKR 2,150 vs 2,543) and that seat factor "led all nine comparisons on 25 flights". `reports/sim_results.md` says "the served policy is time_based". An examiner who reads them will mark the analysis as inconsistent.
3. **The headline result, "seat-factor pricing earns the most Simulated revenue", is fragile, and the repo does not say so.**
   - In the configured simulator almost every flight sells out (100% load), so the policy that charges the most wins.
   - Halving the arrival rate makes match-lowest win (seat factor drops to third). Quartering it makes keep-current win (seat factor sixth). Doubling price sensitivity makes time-based win.
   - A hindsight flat 1.25× price is statistically tied with seat factor, and time-based wins the stress test.

   If this is presented as "seat factor is best", the team should expect hard viva questions.

---

## 2. Requirement-by-requirement checklist

| # | Requirement | Verdict | Evidence |
| --- | --- | --- | --- |
| P1 | Exactly 10 slides in the fixed order | **FAIL** (absent) | No `.pptx`, `.pdf` or `.key` in the repo, the main tree or the Desktop (searched recursively) |
| P2 | Slide 1: team, reg numbers, GitHub and YouTube links | **FAIL** (absent) | As above |
| P3 | Minimum 24 pt, all sources credited | NOT CHECKABLE | No deck |
| P4 | Related work and a baseline on the slides | NOT CHECKABLE | No deck. A baseline exists in the code (median models, keep-current, random) |
| V1 | Public YouTube video, 5 to 8 min, 1080p | NOT CHECKABLE | Not recorded. `scripts/demo_terminal.py` exists in the main tree only (untracked) |
| V2 | Every member speaks; title format; GitHub link first | NOT CHECKABLE | Human checklist |
| V3 | One successful and one unsuccessful case, code or terminal visible | PASS WITH NOTES (tooling) | The untracked `demo_terminal.py` prints a 200, a 422 guardrail block and a 404. Stable over 2 runs. Not committed |
| R1 | Public GitHub repo | **FAIL** | `git remote -v` is empty. No remote is configured |
| R2 | Complete README | **FAIL** | 9 headings. Missing: problem and users, AI techniques and why, results, analysis, structure, team, credits and references, integrity. Also has stale facts and mojibake (see 3.1) |
| R3 | requirements file, pinned | PASS | 16 packages, all `==`. `pip check` reports no broken requirements |
| R4 | LICENSE | PASS | MIT. The fare data is explicitly excluded (`LICENSE` lines 23 to 25) |
| R5 | No secrets | PASS | No key, token or password patterns. No `.env`, `.pem` or sqlite files tracked |
| R6 | Tested fresh install | PASS WITH NOTES | It works with no code fixes. `py -3.12` failed on this machine (a launcher problem, not the repo). pip took 207 s; the bootstrap took about 56 s |
| R7 | `final` tag | **FAIL** | `git tag` is empty |
| Q1 | A real problem and users | PASS | A revenue analyst at PIA, advisory pricing (`AGENTS.md` section 2, the dashboard) |
| Q2 | A course AI technique, with the choice explained | PASS WITH NOTES | Supervised regression (LightGBM vs median), simulation and tabular Q-learning. The rationale is in `reports/viva_qa.md`, but that file is stale |
| Q3 | A named dataset with source and licence, or a simulator | PASS | `data/raw/README.md` covers source, no ownership claimed, academic use, removal on request. The simulator assumptions are in config |
| Q4 | Runnable code | PASS | Fresh clone bootstrap ran end to end; API and dashboard served |
| Q5 | Quantitative evaluation against a simple baseline | PASS | MAE, RMSE and MAPE against two median baselines. Revenue against keep-current, random and a flat multiplier |
| Q6 | Analysis of successes, failures, limitations and improvements | PASS WITH NOTES | It exists in places (`fare_model.md`, the data limits section) but is scattered and partly stale. There is no consolidated analysis section |
| Q7 | Every member contributes and understands the project | NOT CHECKABLE / risk | All 18 commits are by one author (`git log --format='%an'` returns a single name). No contributions section |
| Q8 | All sources acknowledged | **FAIL** | `frontend/` at HEAD is adapted from Ratnesh Kumar's MIT repo (`frontend/LICENSE`), but the README no longer credits it. No library references |

---

## 3. Stage-by-stage findings

### 3.1 Stage 1: repository and reproducibility

**1.1 Tree and documents. PASS WITH NOTES**

- **The HEAD tree still ships code the team considers obsolete.** `app/`, `frontend/` (CRA React), `dashboard/src` (Vite React), `src/api.py`, `src/train.py`, `src/rl.py`, `src/recommend.py`, `src/history.py`, and the v1 tests `tests/test_api.py`, `tests/test_recommend.py` and `tests/test_rl.py` are all tracked. Their deletion exists only as uncommitted changes in the main tree.
- **README** (`README.md`, 185 lines): the problems below cover the README file overall.
  - *Required sections present:* quick start (lines 5 to 39), tests (59 to 63), troubleshooting (65 to 70), architecture (91 to 99), a data limits section (178 to 185), a partial data source, and a link to the demo walkthrough.
  - *Required sections missing:* problem and users, AI techniques and why, results, analysis, project structure, team contributions, credits and references, integrity statement.
  - *Stale facts.*
    - Line 109 says "seven unevenly sampled scrape dates". The data has 20 scrape days.
    - Lines 138 to 141 describe `MASTER_FARES_TRACKER_ISB_KHI.xlsx`, which is not in the repo. They omit `4th file.xlsx` and `final.xlsx`.
    - Line 181 repeats "seven scrape dates".
  - *Mojibake:* 7 lines contain double-encoded characters (`â†’`, `Â·`, `âž”`), and the file starts with a UTF-8 BOM.
  - *Machine-specific path:* line 85 contains `"D:\Program Files\python 3.12\python.exe"`.
  - *Risky advice:* the troubleshooting tip `taskkill /F /IM python.exe` kills every Python process on the machine.
- **`requirements.txt`:** fully pinned. It lacks `scipy`, which LightGBM and scikit-learn pull in transitively; that is acceptable.
- **`.gitignore` (HEAD):** ignores `.venv/`, `models/*`, `data/processed/*`, `*.sqlite3` and the backup folder. It does **not** ignore `.env`, `~$*` Excel lock files or `.idea/` at HEAD.
- **`data/raw/README.md`:** good. It gives per-file scrape days, row counts and the licence note.

**1.2 Secrets and risky files. PASS WITH NOTES**

- **Secrets and binaries:** no secrets, no sqlite files, and no file over 1 MB. The largest file is `frontend/package-lock.json` at 0.65 MB, and the data is under 0.4 MB.
- **Email addresses:**
  - `frontend/LICENSE:85` contains the third-party author's email. That is legitimate, because it is his own licence file.
  - The commit metadata exposes the team member's personal email `aayansiddiqui100@gmail.com`. It becomes public once pushed; this is the author's choice.
- **Scraping:** no scraper or bot-evasion code (no selenium, playwright, cloudscraper or captcha).
- **Analyst names:** none in tracked files. They live only in the untracked audit database, which is correctly ignored.
- **Credits required, and whether present:**

| Source | Used where | Credited in README? |
| --- | --- | --- |
| Ratnesh Kumar, *Airline-ML-Dynamic-Pricing-System* (MIT) | `frontend/` at HEAD. Possibly layout ideas elsewhere | **No.** The credit line was removed, but the code is still tracked |
| Sastaticket public listings | `data/raw/` | Yes (`data/raw/README.md`) |
| LightGBM, scikit-learn, pandas, NumPy, FastAPI, Pydantic, Streamlit, uvicorn, openpyxl, matplotlib, PyYAML, filelock, httpx | Throughout | **No** reference list |
| Course material for Q-learning (Sutton and Barto or the lecture notes) | `src/pricing/rl/qlearn.py` | **No** |
| Any AI coding assistant used to write code | Whole repo (`AGENTS.md` and `CLAUDE.md` are agent instruction files) | **No** integrity statement |

**1.3 Fresh clone and README quick start. PASS WITH NOTES**

| Step (README) | Command | Duration | Result |
| --- | --- | ---: | --- |
| Clone | `git clone D:\Airlinify %TEMP%\airlinify_audit` | about 2 s | 118 tracked files |
| 1 | `py -3.12 -VV` | 0.7 s | **Failed on this machine.** The py-launcher registry points at a missing exe. The README's fallback note covers it |
| 2a | `"...\python 3.12\python.exe" -m venv .venv` | 10.6 s | OK |
| 2b | `.venv\Scripts\python.exe -m pip install -r requirements.txt` | **207 s** | OK. `pip check` is clean |
| 3 | Put data in place | 0 s | Already committed (correct) |
| 4 | `scripts\start_all.bat` | **56 s** to services up | The pipeline took 18 s, the fare model 5 s, the simulator 7 s and the RL study 19 s. The API and dashboard then came up |

- **Rows:** **89,740** observations across **987** flights and **20** scrape days, the documented counts. Of these, 55,279 (61.6%) have no listed price; see the claims audit.
- **Loading twice:** `refresh_data.py` adds 0 new rows, and the archive hash is unchanged (`B5C228637D52`).
- **Git mtime reset:** I set every raw file's mtime to "now", simulating a git checkout. `/data-info` then listed all three files as `pending_raw_files`, but the reload added 0 rows and the hash stayed the same. The data is safe, though the UI shows a spurious "waiting to import" notice.
- **`policy_study_current` after the bootstrap:** **true**, with `policy_version` `baseline:seat_factor`.

**1.4 Reproducibility of numbers. FAIL (artifact missing) / PASS WITH NOTES (equivalent check)**

- **`docs/NUMBERS.md` and its generator are not in the repo,** so the required diff cannot run. As an equivalent, I diffed every generated artifact between the clone and the main tree:
  - *Fare model:* the split and all metrics are **identical** (MAE 3,329.40 / 2,685.69 / 3,441.34).
  - *Archive:* the rows are identical in content, but the **row order differs**. The main tree's archive was built incrementally and the clone's was built in one pass. Because of the order, the **data hash and model version differ** (`f702b73c0ee7` on the main tree, `b5c228637d52` in the clone).
  - *Policy study:* all configured-sensitivity means are identical. One stress-test value differs: Q-learning at −30% is 3,009,992.72 against 3,009,954.82 (−37.90 PKR).
  - *Q-tables:* the hash differs in all three scenarios.
- **Root cause, verified:** Q-learning is deterministic, because two clone runs gave the same hash. The difference comes from `src/pricing/rl/evaluate.py` `evaluation_openings()`, which reads `saved_loads(AUDIT_PATH)`. That is the live, untracked audit database. The main tree's database holds one manual load reading for `2026-12-05_10:00:00_PK-301`, a flight in the RL training set. **Study results therefore depend on local analyst entries.**

**1.5 Git state. FAIL**

- No `final` tag and no remote.
- The working tree is not clean: 42 entries, made up of deletions and untracked scripts.
- The commits are small and well described (18 commits, 29 Nov to 13 Dec), but all are by one author.

### 3.2 Stage 2: data module (`src/pricing/data`). PASS WITH NOTES

These rules from the brief are implemented and verified:

| Rule | How it is implemented |
| --- | --- |
| Wide workbooks | `load.py` `_sheet` |
| Forward-filled dates | `src/clean.fill_departure_dates`, tested |
| Price parsing, with `-` as missing | Edge case: `missing_price` is counted, never set to 0 |
| Rows after departure dropped | `features.normalize_fares`, 18,610 dropped |
| Exact duplicates | Key `scrape_ts + flight_id + fare_class + tier_name` |
| Outliers flagged, not dropped | 890 IQR flags; the rows are kept |
| Airline aliases | `canonical_airline`; lowercase `pia` becomes `PIA` in the CSV test |
| Uppercase airports | Normalised |
| Idempotent append | Verified |
| DCS and seat parsing | `loads.py`, tested in `test_seat_factor.py` |

Edge-case runs on copies of `3 times.xlsx`:

| Case | Behaviour | Verdict |
| --- | --- | --- |
| Extra snapshot column (new timestamp header) | Accepted: 9,607 rows against 8,262 | Good |
| Same workbook twice under different names | 8,262 rows, no duplicates | Good |
| Workbook with a new route footer (ISB→LHE) | Both routes loaded: 16,524 rows | Good |
| One corrupt price cell (`PKR 4x,abc`) | **The whole sheet is skipped** (30,528 cells for `4th file.xlsx`). The skip is reported as "Skipped" in the sources table and the CLI | **Too harsh.** One bad cell drops the entire workbook |
| One corrupt departure time (`25:99 XM`) | Same: whole sheet skipped, with a raw pandas message | Same |
| Blank airline cell | That row is dropped silently and not counted in the report | Minor |
| 0-byte `.xlsx`, alone | `ValueError: No observations remain ... File is not a zip file` | Fails clearly |
| 0-byte `.xlsx` next to a good file | Good file read; empty one "Skipped" | Good |
| Header-only CSV | "Skipped (no fare rows)" | Good |
| CSV with USD prices / missing column | Clear errors ("contains non-PKR prices", "missing columns destination") | Good |
| Minimal scraper CSV (`status=error`, `-`, post-departure row) | Error rows become NaN, `-` becomes NaN, and the post-departure row is dropped | Good |

- **Data-quality report** (`reports/data_quality.md`): informative, giving counts, missing %, exclusions, conflicts, outliers and coverage. It honestly states that "sample values have yet to be verified against Sastaticket".
- **Live spot-check:** **no live check is documented.** README line 109 says the ten sampled prices "matched their workbook cells". That compares the pipeline with the Excel file, not with the live site.

### 3.3 Stage 3: fare model. PASS WITH NOTES

- **Target and features:**
  - The target is `log(price)`.
  - The features are airline, fare class, weekday, hour band, days to departure and weekend. **No flight code.**
  - Only foreign carriers and the `unknown` class are excluded.
- **Leakage controls** (`fare_model.forward_split`):
  - The holdout is later departures (from 2027-01-05) **and** later scrapes (from 2026-12-12). The two windows are disjoint, and the split raises an error if any `flight_id` overlaps.
  - Baselines are fit on train only. I reran the model and the numbers matched exactly.
- **Per-airline metrics:** these are reported. **The model is weakest for the client airline.**
  - LightGBM on PIA: MAPE 20.8% and R² −3.94.
  - The served median on PIA: MAPE 14.4% and R² −1.46.
- **Honesty:** the report states that LightGBM lost and that the median is served (`reports/fare_model.md` line 8). **PASS.**
- **Selection bias:** the served model is chosen by lowest MAE **on the same holdout** that is then reported, so the reported MAE is mildly optimistic. With three candidates the effect is small, but it should be said.
- **A narrow holdout:** 1,749 rows, 108 flights, 2 scrape days and 8 departure days, with lead times of 22.2 to 30.3 days. The training data does cover that range (5,731 training rows have lead ≥ 22.7 days), so "extrapolation" doesn't explain LightGBM's loss. The plausible explanations are:
  - a small, homogeneous holdout where per-cell medians are already good;
  - airline × baggage confounding;
  - and price levels shifting between Nov and Jan departures, which the model cannot see. A median over recent lead-time bands adapts more directly.
- **Required statements:** `reports/fare_model.md` omits the required sentence that the model "cannot see demand, seats left or connecting itineraries" (spec Phase 2). It covers only listings and the direct-service proxy.
- **Artifacts:** versioned (`fare-v2-<hash>-20d-baseline`), with a stale-model flag (`model_stale`) exposed and tested.

### 3.4 Stage 4: recommender and guardrails. PASS WITH NOTES

**Signals the served rule uses** (`recommend/seat_factor.py` `seat_factor_price`):
- current price;
- the median of comparable rival fares (same baggage class);
- days to departure;
- the current seat factor, which is **Simulated** unless a DCS or manual reading exists;
- the expected seat factor from an assumed booking curve;
- and the guardrail ceiling. Thresholds come from config (`pace_threshold` 0.08, `close_days` 7, `late_days` 3, `high_factor` 0.85, `low_factor` 0.40).

Edge-case probes through the clone API, flight PK-369 on 2027-01-10:

| Probe | Result | Note |
| --- | --- | --- |
| Seat factor 0% | −5.43%, "Reduce the fare" | Consistent |
| **Seat factor 100%** (0 seats left, 27.7 days out, price above median) | **Hold** | Questionable. A full flight four weeks out is not raised, because the rule raises only when price ≤ median |
| seats_sold > capacity | 422, message "Enter seats sold with capacity, or enter seat factor instead" | Correctly rejected, but the message is misleading |
| seat_factor 1.2 | 422 | Good |
| Capacity 180 | Uses 180 (33% ahead), hold | Good |
| Price 90,000 (above ceiling) | Clipped to the ceiling 44,875, −50.1%, `applied=true` | Good |
| **Price 9,000, behind pace** | Clipped up to the floor, **+132.7%**, but the reason text says "**Keep the current fare** while there is time" | **Reason contradicts the action.** The `explanation` list does add "Guardrails moved the advisory price", but `seat_factor_explanation`, the field the UI and terminal show, does not |
| Unseen fare class 40 kg with a price | Works, 1 rival | Good |
| Unseen fare class without a price | 404, with an explanation | Good |
| Non-client airline | 403 | Good |
| Already-departed flight (22 Nov) | Still advises (−40.5%) | Acceptable in archive mode, but nothing marks the flight as departed |
| Date with no data | 404, with an explanation | Good |

- **Guardrails:** they **never failed**. Every probe and all 51 tests kept prices inside [floor, ceiling].
- **Advisory only:** there is no publish or push endpoint. Bulk apply requires `confirmed: true`, rejects changes over 3%, and is atomic (a mixed batch was rejected whole).

### 3.5 Stage 5: simulator and studies. PASS WITH NOTES (honesty: needs disclosure)

- **Assumptions:** all 54 numeric simulator and seat-factor parameters carry `ASSUMPTION: no data behind this`. The eight unmarked ones are business settings (guardrails, flag thresholds, bulk threshold), which is correct.
- **Seeds:** fixed at 42. Two runs of `train_rl.py` gave identical Q-tables.
- **Simulated labelling:** "Simulated" appears 79 times in the dashboard source, and the API returns `is_simulated`. One mislabel exists: the untracked `demo_terminal.py` hard-codes "(Simulated)" even when the reading is manual.
- **Re-run:** `train_rl.py` in the clone reproduced every configured-setting mean.
- **Paired claims:** they come from the untracked `scripts/policy_uncertainty.py`, which is not in the repo. In an earlier session they were reproduced to 0.000 PKR drift. The examiner cannot verify them from the repo alone.
- **Sensitivity test** (clone config only, then restored byte-identical). The headline ranking depends on the demand assumptions:

| Change (one parameter) | Winner (served) | Seat factor's rank | Mean load (seat factor) |
| --- | --- | --- | --- |
| None (configured) | Seat factor, 3.398M | 1 | 100% |
| `simulator.daily_arrival_rate` 8 → 4 | **Match lowest**, 2.749M | 3 | 90% |
| `simulator.daily_arrival_rate` 8 → 2 | **Keep current**, 1.492M | 6 | 63% |
| `seat_factor.price_sensitivity` 4 → 8 | **Time-based**, 3.292M | 2 | 96% |

**Circularity.**
- The seat factor that drives the rule is generated by the same simulator that scores it. The expected booking curve is also an assumption.
- In the configured setting almost every policy sells out, so revenue is roughly price × capacity, and the evaluation largely rewards charging more. This is why a hindsight flat 1.25× ties seat factor (−13,286 PKR, 95% CI −31,987 to +5,414).
- The study's ±30% "price sensitivity" check varies only one parameter. It never varies demand volume, the parameter the ranking turns on.
- **This must be stated as the main limitation of the policy results.**

### 3.6 Stage 6: reinforcement learning. PASS WITH NOTES

- **Design:** the state is 6 lead bands × 5 inventory bands × 5 price-index bands × 7 weekdays × 3 pace classes (3,150 states). There are 5 actions (−10%, −5%, hold, +5%, +10%), the reward is daily revenue, there is a guardrail clip, and exploration decays from 1.00 to 0.05 over 12,000 episodes. The design is sound and easy to explain.
- **The lead-time mismatch is described correctly in the earlier session's output, but nowhere in the repo:**
  - training flights have a median of 0.9 days left and a maximum of 11;
  - held-out flights are 22.7 to 30.1 days out;
  - so 88.9% of held-out decisions fall in states never learned, and the greedy policy holds 95% of the time.

  The training curve image (`reports/q_learning_training_curve.png`) is tracked but not referenced or explained.
- **Fallback gate:** `rl/policy.py` `qualifies()` requires a strict win over every comparator in all three sensitivities. This is tested in `tests/test_pricing_api.py` lines 201 to 223: an eligible study serves `rl:q_learning`, an ineligible one falls back, and a stale one falls back to `market_index`. **PASS.**
- **Claims:** `reports/viva_qa.md` says Q-learning "trailed the seat-factor rule in all nine comparisons". That is now false, because time-based leads the stress test. The rule is never shown to be "optimal", which is good.

### 3.7 Stage 7: API. PASS WITH NOTES

I called all 13 endpoints with valid, invalid and missing-data inputs. **No 5xx responses in the full server log.** Status codes and messages:

| Endpoint | Valid | Invalid / missing |
| --- | --- | --- |
| `/health` | 200, 4 ms | — |
| `/routes` | 200, 44 ms | — |
| `/market-prices` | 200 (45 rows), 36 ms | 404 no data (clear message). 422 for a bad date, a lowercase airport or a missing parameter |
| `/competitors` | 200, 109 ms | 403 for a rival airline. 422 when from > to. 404 for an empty range |
| `/price-history` | 200, 46 ms | 404 for a rival flight |
| `/load` GET and POST | 200 / 201 | 404 unknown flight. 422 for a future `as_of`, an empty reading, or sold > capacity |
| `/recommend` | 200, 89 to 149 ms | 403, 404 and 422 as in 3.4 |
| `/decisions` | 201 | 422 for accepted with a different price, edited without a price, a price above the ceiling, a missing or bad reject reason, a double undo, a malformed ID or an empty analyst. 404 for an unknown ID |
| `/decisions/bulk` | 201 | 422 if unconfirmed, over 3%, not pending, empty, or a mixed batch (atomic) |
| `/model-info` | 200, includes `current_policy`, `simulator` and `rl` | — |
| `/data-info` | 200, includes `policy_study_current` | 422 for a bad scenario |
| `/refresh-data` | 200, 5 ms | — |
| `/recommendation-behaviour` | 200, **6.1 s on first call**, 0.00 s after (cached) | — |

- **Audit chain:** for one recommendation the chain was accepted → edited → rejected → pending, and each `supersedes_id` correctly points to the previous record. Records are scoped to the client (`list_decisions` filters by airline).
- **Minor issues:**
  - A lowercase airport is normalised in request bodies but rejected in query strings.
  - CORS allows only `:5173`, the deleted Vite app, which is harmless because Streamlit calls server-side.
  - The `dashboard/dist` static mount is dead code at HEAD.
- **Demo mode** (separate database, `AIRLINIFY_AUDIT_PATH`) **is not in HEAD**; it is uncommitted. At HEAD every recording writes to the real audit log.

### 3.8 Stage 8: dashboard. PASS WITH NOTES (partly NOT CHECKABLE)

- **Rendering:** no Playwright or Selenium was available, so I used headless Chrome at 1920×1080. The Overview rendered within an 8 s virtual budget (2.3 s wall). Visible: the "Demand is simulated" badge, route and date pickers, "How to use this dashboard", five tabs, four navigation cards, and five KPI tiles (market lowest PKR 22,050; client average PKR 26,721; price index 109.0%; 2 client flights; 2 flagged). The screenshot is in `%TEMP%\audit_shots` and was not added to the repo.
- **Not driven:** headless Chrome cannot click, so the tab walkthrough, Accept/Edit/Reject, Undo, bulk apply and CSV export are **NOT CHECKABLE in the browser**. I verified them through the API (3.7) and the code. Code review found:
  - 12 cache decorators and 6 spinners;
  - 14 `st.info` empty states and 16 error or warning states;
  - CSV export for both the recommendations and the decision history;
  - the stale-policy banner, which keys off `policy_study_current`;
  - and consistent source labels (DCS, Manual, Scraper hint, Simulated).
- **Glitches that would be visible in a video:**
  - The default date is hard-coded to 5 Dec 2026 (`dashboard/streamlit_app.py:1044`), but the three demo flights are on 10 Jan 2027, so the presenter must change the date on camera.
  - The `/recommendation-behaviour` grid takes 6 s on first open. Warm it before recording.
  - Touching the raw files (a git checkout) shows "Raw files waiting to import" although nothing is new.
  - No `docs/DEMO_SCRIPT.md` exists. `reports/demo_walkthrough.md` is stale and also has mojibake in the console output.

### 3.9 Stage 9: demo and video readiness. PASS WITH NOTES

- **Terminal demo:** `demo_terminal.py`, untracked, ran 3 times. It refuses to run against the real database without `--allow-real`, which is good. Runs 2 and 3 were identical. It takes 3.6 s, prints 50 lines with a maximum of 64 characters (readable at 1080p), and shows a 200, a meaningful 422 ("Final price must be between PKR 20,942 and PKR 44,875") and a meaningful 404.
- **Demo flights:** `demo_cases.py` uses a throwaway database and gave the same result twice.
  - **A** (PK-369, 16:30): 29,746 → 28,556, −4.00%, behind pace, price index 1.081.
  - **B** (PK-301, 10:00): 24,736 → 27,364, +10.62%, ahead of pace.
  - **C** (PK-309, 19:00): hold at 29,746, on pace.
- **Fragility, demonstrated:** after I posted one manual reading (seat factor 0.4) for flight A during the API probes, the terminal demo showed flight A as **hold**, not decrease. That reading was then also labelled "(Simulated)". Any rehearsal that uses "Update actual load" permanently changes the demo unless the database is reset. Since demo mode and the reset script are uncommitted, this is **HIGH** for the video.
- **Timing:** a success plus a failure fits comfortably in 2 to 3 minutes. The terminal part takes about 40 s on screen.

**Suggested 5 to 6 minute video outline**

| Time | Segment | Content | Suggested speaker |
| --- | --- | --- | --- |
| 0:00 to 0:40 | Introduction | Problem, users (PIA revenue analyst), why advisory | Member 1 |
| 0:40 to 1:40 | Data and approach | Sastaticket scrapes (89,740 rows, 20 days), pipeline diagram, fare model vs median baseline, simulator, Q-learning | Member 2 |
| 1:40 to 3:40 | Live demo | Dashboard: Overview, Market Fares, flight A → Recommendation (seat factor, pace, reason). Accept A, Edit B, Reject C, then Decision history. Then the terminal: success, guardrail block, no-data 404 | Member 3 (driver) with Member 1 narrating |
| 3:40 to 4:50 | Results and analysis | LightGBM lost (MAE 3,441 vs 2,686). Seat factor vs time-based paired result. **Then the caveats:** hindsight 1.25× tie, stress-test loss, demand-volume sensitivity, Q-learning lead-time mismatch | Member 4 |
| 4:50 to 5:30 | Conclusion | What works, limitations, what real DCS data would change, links | Member 2 |

### 3.10 Stage 10: slides and claims. FAIL (no slides). Claims audited in section 6.

### 3.11 Stage 11: tests and code quality. PASS WITH NOTES

- **Suite:** **51 passed, 0 failed, 4.58 s** (5.6 s wall) at HEAD, with 15 deprecation warnings from libraries. The earlier session's "44 passing" applied to the uncommitted tree.
- **Coverage** (`coverage run --source=src`): **79% overall**. Weak spots:
  - `rl/evaluate.py` 24% (the study harness);
  - `sim/evaluate.py` 44%;
  - `models/fare_model.py` 57% (training and report paths);
  - the v1 `src/train.py` 31%;
  - and **the dashboard has no tests**.
- **Strong coverage:** `qlearn.py` 100%, `sim/demand.py` 100%, `seat_factor.py` 98%, `schemas.py` 97%, `audit/log.py` 94%, `service.py` 93%.
- **Strengths:** a clear package layout; docstrings on nearly every function; type hints throughout; Pydantic validation at the trust boundary; config-driven parameters; atomic file writes (`_write_text`); file locks; and SQLite transactions with `BEGIN IMMEDIATE`.
- **Weaknesses:**
  - v2 depends on v1 modules (`src/clean.py`, `src/predict.py`, `src/features.py`), which blurs the "archive v1" story.
  - The dashboard is one 1,110-line file.
  - Logging is `print`-based.
  - There is a dead static mount and a stale CORS allow-list.
  - `rl/evaluate.py` reaches into the live audit database (see 1.4).
  - Three near-identical spec files (`AGENTS.md`, `CLAUDE.md`, `PROJECT_SPEC.md`) are tracked.
  - **The old v1 code and two React frontends are still tracked and not archived at HEAD.**

---

## 4. What the team did well

1. **Leakage-aware evaluation.**
   - The split is flight-disjoint, with a forward-date holdout and a separate later-scrape holdout.
   - It raises an error on any overlap (`fare_model.forward_split`), and a test checks it (`test_forward_split_disjoins_departures_scrapes_and_flight_ids`).
   - Flight code is deliberately excluded.
2. **An honest negative result.**
   - LightGBM lost to a median baseline. The project serves the baseline and says so in the report (`reports/fare_model.md` line 8).
   - Q-learning is served only if it beats every baseline in all settings. The gate is implemented and tested (`test_pricing_api.py` lines 201 to 223).
3. **Statistical discipline (main tree).** Matched episodes, paired standard errors, flight-level intervals, and a hindsight-multiplier check. These are rare in course projects, though the files still need committing.
4. **Reproducibility.**
   - Seeded and deterministic: two Q-learning runs gave an identical table hash.
   - The one-command bootstrap goes from a fresh clone to a running app in about 56 s, plus pip.
   - All fare-model metrics reproduce exactly in a clean clone.
5. **Robust data handling.**
   - The append is idempotent and survives an mtime reset.
   - `-` is never treated as zero. Outliers are flagged and kept.
   - Every source is accounted for in the quality report, and inputs in the wrong currency or with missing columns are rejected clearly.
6. **Guardrails and advisory design.**
   - No recommendation ever escaped [floor, ceiling] in any probe.
   - There is no auto-publish. Bulk apply needs confirmation, is limited to 3%, and is atomic.
   - The audit log is append-only and keeps a supersedes chain.
7. **API quality.** Thirteen endpoints, every error a 4xx with a human-readable message, **zero 5xx responses** across more than 100 probe calls, and fast responses (most under 150 ms).
8. **Assumption hygiene.** All 54 invented parameters are labelled `ASSUMPTION`, and "Simulated" labelling is pervasive in the API and UI.
9. **Data ethics.** Only public listings are used. There is no scraper with evasion code, a clear licence note, and a single-client design with no cross-airline sharing of private data.
10. **Testing.** 51 fast tests (4.6 s) covering data, model split, API workflow, audit migration, simulator invariants (capacity never exceeded, price sensitivity) and the RL environment, at 79% line coverage.
11. **UX.** A dark, professional dashboard with how-to text, tooltips on every KPI, empty and error states, and CSV export.

---

## 5. Improvements

### 5.1 Quick wins before 15 December

| ID | Area | Finding | Severity | Effort | Who | Fix before 15 Dec? |
| --- | --- | --- | --- | --- | --- | --- |
| B1 | Repo | HEAD ships the v1 code and both React apps. The bootstrap, demo, reset and uncertainty scripts are untracked. The committed state is not what the team tested | BLOCKER | 20 min | Agent | Yes |
| B2 | Slides | No deck exists (50 marks) | BLOCKER | 4 to 6 h | Humans (agent can draft content) | Yes |
| B3 | Video | Not recorded (30 marks) | BLOCKER | 3 to 4 h | Humans | Yes |
| B4 | README | Missing problem and users, AI techniques, results, analysis, structure, team, credits and references, integrity. Stale facts (7 scrape dates, MASTER workbook), mojibake, a machine-specific path | BLOCKER | 1.5 h | Agent plus humans (names and roles) | Yes |
| B5 | Claims | `viva_qa.md`, `demo_walkthrough.md` and `sim_results.md` contain false or stale results | BLOCKER | 40 min | Agent | Yes (regenerate or archive) |
| B6 | Credit | `frontend/` (Ratnesh Kumar, MIT) is tracked with no README credit. No library or course references | BLOCKER | 15 min | Agent plus a human to confirm what was reused | Yes |
| B7 | Git | No remote, no `final` tag, dirty tree | BLOCKER | 10 min | Human (push, tag) | Yes |
| H1 | Analysis | The ranking is not robust to demand volume (3.5). Almost every policy sells out, so the evaluation rewards higher prices | HIGH | 30 min to disclose; 2 h to add an arrival-rate sensitivity to the study | Agent | Disclose: yes. Re-run: optional |
| H2 | Analysis | Hindsight 1.25× ties seat factor; time-based wins the stress test; the Q-learning lead-time mismatch. None of this is in tracked docs | HIGH | 30 min | Agent | Yes |
| H3 | Demo | Manual loads persist and change the demo flights. Demo mode and reset are uncommitted. The terminal mislabels a manual reading as Simulated | HIGH | 20 min | Agent | Yes |
| H4 | Team | A single git author; no contributions section | HIGH | 30 min | Humans | Yes (document roles honestly) |
| H5 | Numbers | No `docs/NUMBERS.md` single source of truth; the paired-test script is not committed | HIGH | 45 min | Agent | Yes |
| M1 | Repro | The policy study reads the live audit database, so results depend on local manual entries | MEDIUM | 20 min | Agent | Yes (read only committed or imported loads, or document) |
| M2 | Repro | Archive row order depends on load history, which changes the data hash and model version between machines | MEDIUM | 20 min | Agent | Optional (sort before writing, or document) |
| M3 | Data | One bad cell drops a whole workbook | MEDIUM | 45 min | Agent | Optional (document now; fix later) |
| M4 | Explainability | The reason text contradicts the action when guardrails clip ("Keep the current fare" with +132.7%) | MEDIUM | 15 min | Agent | Yes |
| M5 | Policy logic | A 100%-full flight 28 days out is held, not raised | MEDIUM | 10 min to document | Agent | Document only |
| M6 | Model eval | The served model is chosen on the same holdout it is scored on | MEDIUM | 10 min to state; 1 h for a validation split | Agent | State it |
| M7 | Demo | `/recommendation-behaviour` takes 6 s on first call | MEDIUM | 5 min | Human (warm up) | Yes |
| M8 | Data | No documented live-site spot check | MEDIUM | 30 min | Human | Yes (check 10 rows, record them) |
| M9 | README | `taskkill /F /IM python.exe` advice kills all Python processes | MEDIUM | 5 min | Agent | Yes |
| L1 | Dashboard | Default date 5 Dec 2026, but the demo flights are on 10 Jan 2027 | LOW | 5 min | Agent or human | Optional |
| L2 | Report | `fare_model.md` lacks the "cannot see demand, seats left, connecting itineraries" sentence | LOW | 5 min | Agent | Yes |
| L3 | Report | `recommendation_behaviour.md` is stale (built with the 30 Nov model) | LOW | 5 min | Agent | Yes (regenerate) |
| L4 | API | A lowercase airport is rejected in queries but normalised in bodies; the sold > capacity message is misleading | LOW | 15 min | Agent | Optional |
| L5 | API | Dead `dashboard/dist` mount and a stale CORS origin | LOW | 5 min | Agent | Optional |
| L6 | UI | A spurious "Raw files waiting to import" after a git checkout | LOW | 20 min | Agent | Optional |
| L7 | Repo | `.gitignore` at HEAD lacks `.env`, `~$*` and `.idea/` | LOW | 2 min | Agent | Yes |
| L8 | Repo | Three duplicate spec files tracked; the agent instructions are visible | LOW | 5 min | Human decision | Mention in the integrity statement |

### 5.2 Future work, after submission

- Calibrate arrival rates and the booking curve with real DCS loads. Evaluate policies under a range of demand volumes, not just price sensitivities.
- Train Q-learning on episodes that match the held-out lead times (for example, replay earlier departures from earlier scrape dates), or use function approximation.
- Use a separate validation split for model selection, and add rolling-origin evaluation as more scrape days arrive.
- Make cell-level parse errors skip a row, not a sheet, and count them in the quality report.
- Split the 1,110-line dashboard into modules and add smoke tests.
- Remove the v2 dependency on the v1 `src/*.py` helpers.

---

## 6. Claims audit

No slides exist, so this covers the tracked README and reports at HEAD. The reference numbers are the clone's regenerated artifacts.

| # | Where | Claim | Evidence | Verdict |
| --- | --- | --- | --- | --- |
| C1 | `reports/viva_qa.md` "Why LightGBM?" | "On 340 later listed fares, its MAE was PKR 2,150.38 versus PKR 2,543.23 for the stronger median baseline" | Current holdout: 1,749 fares. LightGBM 3,441.34, lead-time median 2,685.69. LightGBM **lost** | **False (stale)** |
| C2 | `reports/viva_qa.md` "Why serve a rule first?" | "The seat-factor rule led all nine scenario and sensitivity comparisons on 25 held-out PIA flights" | 23 held-out flights; time-based wins all 3 stress-test comparisons | **False** |
| C3 | `reports/viva_qa.md` "Why tabular Q-learning" | "It trailed the seat-factor rule in all nine comparisons" | In the stress test it trails time-based, not seat factor | **Inaccurate** |
| C4 | `reports/viva_qa.md` limits | "Seven uneven scrape dates" | 20 scrape days | **Stale** |
| C5 | `reports/demo_walkthrough.md` 3:55 row | "LightGBM's average error was about PKR 2,150 on 340 reserved listings" | As C1 | **False (stale)** |
| C6 | `reports/demo_walkthrough.md` 2:35 row | "The seat-factor rule led at all three sensitivity levels in each scenario" | It loses the stress test | **False** |
| C7 | `reports/sim_results.md` line 5 | "The served policy is **time_based**" | The API serves `baseline:seat_factor` (`/data-info policy_version`). This report is the separate Phase 5 fixed-quote study | **Misleading** (it should say "Phase 5 winner, not the served policy") |
| C8 | `README.md` line 109 | "The workbook data currently spans seven unevenly sampled scrape dates" | 20 | **Stale** |
| C9 | `README.md` lines 136 to 176 | Workbook inspection of `MASTER_FARES_TRACKER_ISB_KHI.xlsx` and `3 times.xlsx` only | MASTER is not in the repo; `4th file.xlsx` and `final.xlsx` are missing | **Stale** |
| C10 | `README.md` line 109 | "All ten prices sampled in Phase 7 matched their workbook cells" | Workbook-to-pipeline only; no live comparison is documented | **Accurate, but easy to over-read.** Say "not verified against the live site" |
| C11 | `README.md` line 95 | "The seat-factor rule leads the current study" | True in the baseline and high-variation settings. False in the stress test. Not robust to arrival rate (3.5) | **Incomplete** |
| C12 | `README.md` line 113 | "The API uses Q-learning only if it beats every comparator ... at all three Simulated sensitivity settings" | Implemented and tested | **Accurate** |
| C13 | `README.md` line 26 | "On the first run this ... takes a few minutes" | 56 s bootstrap plus 207 s pip | **Accurate** |
| C14 | `README.md` line 31 | "Pick ... 5 December 2026" | Works, but the demo flights are on 10 Jan 2027 | OK |
| C15 | `reports/fare_model.md` | Missing the required "cannot see demand, seats left, connecting itineraries" sentence | Spec Phase 2 | **Omission** |
| C16 | `reports/data_quality.md` | "89,740 retained observations" | Includes 55,279 rows (61.6%) with no listed price. Slides that say "89,740 fares" overstate the priced data, which is 34,461 rows, or 33,871 in the domestic modelling subset | **Easy to misquote.** Say "observations" |
| C17 | Earlier chat summaries (not in the repo) | "44 tests passing" | 51 at HEAD | Use the number from the final commit |
| C18 | Main-tree untracked `demo_terminal.py` | Prints "(Simulated)" for every seat factor | Wrong when the reading is manual | **Mislabel** |

No tracked file calls anything "optimal" or "proven", and the "Simulated" labels are consistent. Credit is due here.

---

## 7. Viva questions and model answers

1. **Why this problem, and who is the user?**
   *Evidence:* `AGENTS.md` sections 1 and 2; the dashboard.
   *Answer:* A PIA revenue analyst needs to see where PIA sits against public rival fares and what to change. We built an advisory tool, not a consumer search site, because pricing decisions need human context and accountability.

2. **Which AI techniques did you use, and why these?**
   *Evidence:* `fare_model.py`, `sim/`, `rl/qlearn.py`.
   *Answer:* We used supervised regression for the market reference fare, a simulation model because there is no sales data, and tabular Q-learning for sequential pricing. Tabular methods are inspectable state by state, and we compared every method against simple baselines first.

3. **LightGBM lost to a median. Why, and why keep it?**
   *Evidence:* `reports/fare_model.md`: 3,441 against 2,686 PKR MAE.
   *Answer:* The holdout is small and homogeneous (1,749 fares, 2 scrape days, lead times 22 to 30 days), where per-airline, baggage and lead-band medians are already strong. Fare levels also shift between Nov and Jan departures in ways our features don't capture. We keep LightGBM as a reported candidate, and the system serves whichever model has the lower holdout error.

4. **You chose the served model on the holdout. Isn't that optimistic?**
   *Evidence:* `train_fare_model` selects on `held_out`.
   *Answer:* Yes, slightly. With three candidates the bias is small. A proper fix is a separate validation window, which we list as future work.

5. **How did you prevent leakage?**
   *Evidence:* `forward_split`, plus its test.
   *Answer:* Rows of one flight stay together. Training uses earlier departures **and** earlier scrapes, and the code raises an error if any flight ID overlaps. Flight code is never a feature.

6. **Why is demand simulated, and what did you assume?**
   *Evidence:* `config/config.yaml`; all 54 values marked ASSUMPTION.
   *Answer:* The workbooks contain listings only, and the DCS column holds `-`, Skipped or N/A. We simulate Poisson arrivals and logistic purchases against price relative to rivals. Every parameter is labelled an assumption and seeded.

7. **Isn't your evaluation circular?**
   *Evidence:* 3.5.
   *Answer:* Partly. The seat factor the rule reacts to comes from the same simulator that scores it. The results therefore show how the rules behave under our assumptions, not real-world revenue.

8. **What happens if demand is lower than you assumed?**
   *Evidence:* the sensitivity runs (3.5).
   *Answer:* The ranking changes. At half the arrival rate match-lowest wins, and at a quarter keep-current wins. At the configured rate nearly every flight sells out, which favours higher prices. Calibrating demand volume is the first thing real DCS data would fix.

9. **Is seat-factor pricing shown to be optimal?**
   *Evidence:* the paired results; the hindsight 1.25× result.
   *Answer:* No. It beats time-based by about PKR 103k per episode on the same simulated markets (16 of 23 flights). A hindsight flat 1.25× price is statistically tied with it, and time-based wins the stress test. It is the best of our explainable rules in the baseline setting, nothing more.

10. **What does the hindsight 1.25× result mean?**
    *Answer:* With full hindsight on the held-out flights, a flat 25% price rise does about as well as seat factor. Most of the gain comes from charging more in a market that sells out, not from reacting to pace. The 1.25× was chosen using held-out data, so it isn't a fair competitor, but it bounds what the rule adds.

11. **Why wasn't Q-learning served?**
    *Evidence:* `qualifies()`; `eligible: false`.
    *Answer:* It had to beat every comparator in all three sensitivities, and it lost by about PKR 0.5M per episode to the best rule. It ties with random (−636 PKR, SE 13,217).

12. **Why did Q-learning do no better than random?**
    *Evidence:* training lead median 0.9 days against held-out 22.7 to 30.1.
    *Answer:* Training flights were early departures with at most 11 days left, while test flights were 23 to 30 days out. 88.9% of test decisions fell in states it never learned, so it defaulted to "hold". That is a train/test mismatch from the forward split, not a bug.

13. **Why tabular Q-learning and not DQN?**
    *Answer:* With 3,150 discrete states and 5 actions a table is enough and is inspectable. The spec says to try DQN only if tabular is clearly too weak, and our tabular result failed because of data coverage, not capacity.

14. **What signals does the served rule use?**
    *Evidence:* `seat_factor_price`.
    *Answer:* Current price, the median of comparable rival fares, days to departure, the current seat factor against the expected booking curve (Simulated unless DCS or manual), and the guardrail ceiling.

15. **Can a recommendation ever break the guardrails, or be published automatically?**
    *Evidence:* `clip_price`, the audit validation, and the probes.
    *Answer:* No. Every price is clipped to 0.7 to 1.5 times the expected fare, and edits outside that range are rejected with a 422. Nothing is published; the analyst must accept, edit or reject, and every action is logged with a supersedes chain.

16. **Is scraping Sastaticket legal and ethical? Is there a price-fixing risk?**
    *Evidence:* `data/raw/README.md`, `LICENSE`.
    *Answer:* We used only public listings, collected politely for coursework. We claim no ownership, will remove them on request, and the use is academic only. The tool serves one airline using public rival data and its own data. It never shares one airline's private data or coordinates prices, which is the price-fixing line.

17. **Your seat factor for flight A was 4.7%. Where does that number come from?**
    *Answer:* It is a Simulated opening estimate seeded per flight. If an analyst enters a DCS or manual reading, that reading takes priority and the label changes to Manual or DCS.

18. **A flight is 100% full 28 days out and your rule says "hold". Why?**
    *Answer:* The rule raises only when the flight is ahead of pace and priced at or below the market median. That is a deliberate conservative choice, but it is a weakness, and we would add an inventory-based raise.

19. **What did each team member build, and could each of you explain any module?**
    *Evidence:* the git history has one author.
    *Answer:* Each member should name concrete modules and show they can walk through the whole pipeline. The current history doesn't show contributions, so the README section must state them honestly.

20. **What would real DCS data change?**
    *Answer:* We would calibrate the arrival rate, booking curve and price sensitivity, validate on later flights, and enable the gated `real_seat_factor` feature after 200 real snapshots. The policy ranking would very likely change, as our sensitivity test shows.

---

## 8. Human checklist (could not be checked by the audit)

- [ ] **Slides:** exactly 10, in the required order. Slide 1 alone holds names, reg numbers, the GitHub link and the YouTube link. All text ≥ 24 pt. Every external source credited. Results compared against a baseline. Numbers taken from one regenerated numbers file.
- [ ] **Video:** 5 to 8 min, 1080p, public (check in a private or incognito window). Title exactly "AI Project: Airlinify | [Reg Numbers]". GitHub link first in the description. **Every member speaks.** One success and one failure, with the terminal visible.
- [ ] **Before recording:** use demo mode (commit it first), reset the demo database, open `/recommendation-behaviour` once to warm the cache, set the date to 10 Jan 2027, and do not enter manual loads for flights A, B or C.
- [ ] **GitHub:** create the remote, push `main`, make the repo **public**, and create and push the `final` tag on the submission commit. Check the README renders without mojibake.
- [ ] **Names, reg numbers and roles** in the README team section. Make the roles match what each member can explain.
- [ ] **Confirm reuse:** did any code, layout or styles from Ratnesh Kumar's repo survive into `dashboard/`? If so, keep the credit and licence. If `frontend/` is removed, say so.
- [ ] **AI-assistant use:** state honestly in the integrity statement whether coding agents were used (the repo contains `AGENTS.md` and `CLAUDE.md`).
- [ ] **Live spot-check:** compare 10 scraped prices with the live Sastaticket page, and record date, flight, baggage, workbook price and live price.
- [ ] **Commit author email:** confirm you are happy for it to become public.
- [ ] **Course check:** confirm the AI techniques match the course syllabus.
