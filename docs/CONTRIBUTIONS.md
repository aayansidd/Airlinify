# Team contributions

Each member fills in their own row and commits it under their own name. Nothing here has been confirmed yet. The bracketed fields are placeholders.

| Member | Reg. number | Modules owned | What they can explain in the viva |
| --- | --- | --- | --- |
| Sabeeh Ahmad | 554151 | `[MODULES: to be confirmed by Sabeeh]` | `[TOPICS: to be confirmed by Sabeeh]` |
| Aayan Siddiqui | 570014 | `[MODULES: to be confirmed by Aayan]` | `[TOPICS: to be confirmed by Aayan]` |
| Shivam Kumar | 555585 | `[MODULES: to be confirmed by Shivam]` | `[TOPICS: to be confirmed by Shivam]` |

Every member should also be able to explain the whole pipeline end to end, and the limitations in [LIMITATIONS.md](LIMITATIONS.md).

## Suggested module split (accept, swap or change)

| Area | Code and docs | Suggested owner |
| --- | --- | --- |
| Data and scraping | `src/pricing/data/`, `src/clean.py`, `data/raw/README.md`, `reports/data_quality.md`, `docs/SPOT_CHECK.md` (the collector itself is outside the repo) | `[NAME]` |
| Fare model and recommender | `src/pricing/models/`, `src/pricing/recommend/`, `reports/fare_model.md`, `docs/PRICING_RULE.md` | `[NAME]` |
| Simulator and RL | `src/pricing/sim/`, `src/pricing/rl/`, `scripts/policy_uncertainty.py`, `scripts/demand_sensitivity.py`, `reports/seat_factor_variation.md` | `[NAME]` |
| API and audit | `src/pricing/api/`, `src/pricing/audit/`, `tests/test_pricing_api.py`, `tests/test_pricing_audit.py` | `[NAME]` |
| Dashboard and demo | `dashboard/`, `scripts/start_demo.bat`, `scripts/demo_terminal.py`, `docs/DEMO_SCRIPT.md` | `[NAME]` |
| Report and video | `README.md`, `docs/NUMBERS.md`, `reports/viva_qa.md`, `docs/VIDEO_SCRIPT.md`, slides and video (made outside the repo) | `[NAME]` |

## Committing your part

- Commit under your own name and email (`git config user.name "..."`, `git config user.email "..."`).
- A good first commit for each member is filling in their own row above.
- Do not commit on behalf of another member.
