# Airlinify viva Q&A

Honest short answers. Every number is from [docs/NUMBERS.md](../docs/NUMBERS.md), and every revenue, seat-factor and load figure is **Simulated**.

### Who uses Airlinify, and what problem does it solve?

A revenue analyst at the client airline, PIA, on the Islamabad to Karachi route. The analyst sees where PIA's fares sit against the public rival listings and gets an advisory price per flight with a plain-English reason. The analyst then accepts, edits or rejects it, and the decision is logged. Nothing is published automatically.

### Which AI techniques did you use, and why?

- **Supervised regression** estimates the market reference fare. We tried LightGBM against two median baselines.
- **A simulator** stands in for demand, because no sales data exists.
- **Tabular Q-learning** is the sequential pricing agent, chosen because every state's learned values can be inspected.

Simple baselines came first for each technique, and the more complex method had to beat them before it could be used.

### Why did LightGBM lose, and which model is served?

The median by airline, baggage and lead time is served. Its holdout MAE is 2,686 PKR, against LightGBM's 3,441 PKR.

The holdout is small and homogeneous: 1,749 fares from 108 flights, 2 scrape days and departures 22 to 30 days out. Per-cell medians are already strong there. The features also miss what moves fares between November and January departures.

We pick the served model by the lowest holdout MAE. Because the choice is made on the same holdout, its MAE is slightly optimistic.

### How did you prevent leakage?

Rows of one flight never appear in both training and testing. Training uses earlier departures and earlier scrapes, while the holdout uses departures from 2027-01-05 and scrapes from 2026-12-12. The split raises an error if any flight ID overlaps, and flight code is never a feature.

### Why is demand simulated, and what does that mean for your results?

The workbooks contain only listings, and the DCS column is `-`, `Skipped` or `N/A`. The simulator draws seeded Poisson arrivals and logistic purchase decisions against price relative to rivals. Every parameter is a labelled assumption.

The results therefore show how the rules behave under those assumptions, not real revenue.

### Is the seat-factor rule the best policy?

Only in the configured setting, and only narrowly.

**Where it wins.** It beats time-based by 103,148 PKR per episode (paired 95% interval 93,854 to 112,443; 16 of 23 flights).

**Where it doesn't.**
- A flat 1.25x price chosen in hindsight ties it (−13,286 PKR, interval −31,987 to 5,414).
- In the stress test, time-based beats it.
- At half the arrival rate, match lowest wins; at a quarter, keep current wins.

At the configured level nearly every flight sells out, so the policy that charges the most wins. Only real load data can settle this.

### Why wasn't Q-learning served, and why did it do no better than random?

It must beat every comparator at all three price sensitivities to be served. It ranks seventh in the baseline scenario and ties random (−636 PKR, SE 13,217).

The cause is a train/test mismatch. Training flights had at most 11 days left (median 0.9), while held-out flights had 22.7 to 30.1. So 88.9% of held-out decisions fall in states it never learned, and it holds 95.1% of the time.

### What signals does the served rule use?

Days to departure, through the expected booking curve and the 7-day and 3-day branches. The seat factor and pace. The current fare against the rival median. Scarcity near departure. And the guardrails, which are 0.7 to 1.5 times the expected fare.

The weights are hand-set, not learned. See [docs/PRICING_RULE.md](../docs/PRICING_RULE.md).

### Isn't the evaluation circular?

Partly. Without real loads, the seat factor the rule reacts to comes from the same simulator that scores it. We say so, and we report the demand-level sensitivity instead of a single headline.

### Is scraping Sastaticket acceptable? Is there a price-fixing risk?

We used only public listings collected for coursework. We claim no ownership, will remove them on request, and use them for academic work only. The scraper is not in the repository.

The tool serves one airline using public rival listings plus that airline's own data. It never shares an airline's private data or coordinates prices between competitors.

### Why does a human approve every price?

The analyst has context the model lacks, such as promotions, inventory and strategy. They can accept, edit within the guardrails, or reject with a reason. Every decision, undo and revision is kept with a link to the record it replaces.

### What would you do with real DCS data?

Calibrate the arrival rate, booking curve and price sensitivity on earlier flights, then validate on later flights. Re-run the policy study at the calibrated demand level, which may change the ranking. Enable the fare model's seat-factor feature once 200 real load snapshots exist.
