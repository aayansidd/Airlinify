# Team contributions

Proposed split, to be confirmed by each member. Each member confirms their row by committing it under their own name.

| Member | Reg. number | Modules owned | What they can explain in the viva |
| --- | --- | --- | --- |
| Sabeeh Ahmad | 554151 | Pricing rule and guardrails (`src/pricing/recommend/`), demand simulator and policy comparison (`src/pricing/sim/`), README, docs and viva Q&A | What seat factor and booking pace are, how the rule lowers, raises or holds a price, how the simulator generates bookings and why results are labelled Simulated, how to read the policy table, and the limitations |
| Aayan Siddiqui | 570014 | Data collection and cleaning (`src/pricing/data/`, `data/raw/README.md`, `reports/data_quality.md`, `docs/SPOT_CHECK.md`) and the fare model (`src/pricing/models/`, `reports/fare_model.md`) | How fares were collected, the cleaning rules (a missing price is never zero), the split by flight and date and why random splits leak, the spot-check, and why the median baseline beat LightGBM |
| Shivam Kumar | 555585 | API and audit log (`src/pricing/api/`, `src/pricing/audit/`), dashboard and demo scripts (`dashboard/`, `scripts/start_demo.bat`, `scripts/demo_terminal.py`), and Q-learning (`src/pricing/rl/`) | The API endpoints and validation, why a price outside the guardrails returns 422, how the audit log never deletes decisions, how the dashboard links the market and recommendations views, and how Q-learning works and why it did not transfer to later flights |

Every member should also be able to explain the whole pipeline end to end, and the limitations in [LIMITATIONS.md](LIMITATIONS.md).

## Suggested module split (accept, swap or change)

| Area | Code and docs | Suggested owner |
| --- | --- | --- |
| Data and scraping | `src/pricing/data/`, `src/clean.py`, `data/raw/README.md`, `reports/data_quality.md`, `docs/SPOT_CHECK.md` (the collector itself is outside the repo) | Aayan |
| Fare model | `src/pricing/models/`, `reports/fare_model.md` | Aayan |
| Recommender | `src/pricing/recommend/`, `docs/PRICING_RULE.md` | Sabeeh |
| Simulator | `src/pricing/sim/`, `scripts/policy_uncertainty.py`, `scripts/demand_sensitivity.py`, `reports/seat_factor_variation.md` | Sabeeh |
| RL | `src/pricing/rl/` | Shivam |
| API and audit | `src/pricing/api/`, `src/pricing/audit/`, `tests/test_pricing_api.py`, `tests/test_pricing_audit.py` | Shivam |
| Dashboard and demo | `dashboard/`, `scripts/start_demo.bat`, `scripts/demo_terminal.py`, `docs/DEMO_SCRIPT.md` | Shivam |
| Report and video | `README.md`, `docs/NUMBERS.md`, `reports/viva_qa.md`, `docs/VIDEO_SCRIPT.md`, slides and video (made outside the repo) | Sabeeh for README, docs and viva Q&A; all three for the video |

## Committing your part

- Commit under your own name and email (`git config user.name "..."`, `git config user.email "..."`).
- A good first commit for each member is filling in their own row above.
- Do not commit on behalf of another member.

Each member can explain the whole pipeline end to end; the owners above are the first point of contact for each area.
