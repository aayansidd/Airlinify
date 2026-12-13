# The served pricing rule: seat factor and booking pace

This page documents the rule the API serves today (`policy_used: baseline:seat_factor` in the baseline scenario). It changes nothing. All numbers come from [NUMBERS.md](NUMBERS.md); all thresholds come from `config/config.yaml` (section `seat_factor`).

## Where it lives

| Step | File | Function |
| --- | --- | --- |
| Build the quote: current fare, rival snapshot, expected fare, floor and ceiling | `src/pricing/recommend/service.py` | `prepare_quote` |
| Expected fare (the "reference fare") | `src/pricing/models/fare_model.py` | `predict_expected_fare` (serves the airline x baggage x lead-time median) |
| Rival snapshot (lowest, median, mean of comparable rivals) | `src/pricing/recommend/service.py` | `rival_snapshot` |
| Seat factor reading (DCS or Manual if present, else Simulated) | `src/pricing/recommend/seat_factor.py` and `src/pricing/api/main.py` | `select_real`, `simulated_opening`, `opening_load` |
| Expected seat factor at this lead time | `src/pricing/recommend/seat_factor.py` | `expected_factor` (linear interpolation of the booking curve) |
| Pace label | `src/pricing/recommend/seat_factor.py` | `pace_class` |
| The rule itself | `src/pricing/recommend/seat_factor.py` | `seat_factor_price` |
| Guardrails and the action label | `src/pricing/recommend/service.py` | `FareQuote.clip_price`, `price_move`, `seat_factor_advice` |
| Which policy is served | `src/pricing/rl/policy.py`, `src/pricing/api/main.py` | `active_study`, `promoted_table`, `policies` |

## The signals it uses

1. **Days to departure.** It is measured from the latest eligible public scrape to departure. It enters in two ways: through the expected booking curve, and through the near-departure branches below.
2. **Seats sold and the seat factor (seats sold / capacity).** A DCS or Manual reading wins if one exists. Otherwise the seat factor is a seeded **Simulated** opening estimate. Capacity defaults to 150 seats (an assumption) unless it is configured or reported.
3. **Pace.** Pace is the seat factor minus the expected seat factor from the assumed booking curve:

   | Days to departure | 0 | 3 | 7 | 14 | 21 | 30 | 40 |
   | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
   | Expected seat factor | 0.90 | 0.78 | 0.64 | 0.45 | 0.26 | 0.12 | 0.00 |

   A gap above +`pace_threshold` (0.08) is **ahead**, a gap below −0.08 is **behind**, and anything in between is **on pace**.
4. **Price against the rival median.** The rival median is the median listed fare of other domestic airlines on the same departure date and baggage class, at the latest snapshot. The rule only asks whether the current fare is above the median, or at or below it. The **rival lowest fare is not used by this rule**. It is shown in the explanation and used by the separate "match lowest" baseline.
5. **Scarcity near departure.** Within `close_days` (7) of departure, a high or low seat factor overrides the pace logic.
6. **Guardrails.** The floor is ceil(0.70 x expected fare) and the ceiling is floor(1.50 x expected fare), plus an optional `min_price_pkr` (unset). Every proposal is rounded and clipped to [floor, ceiling]. The ceiling is also an input to the scarcity branch.

## The rule, in order (`seat_factor_price`)

`gap = seat factor - expected`. The step size is `step = min(max_step, max(min_step, |gap| x step_per_gap))` = `min(0.12, max(0.04, |gap| x 0.35))`. The rule checks the conditions in this order and stops at the first one that matches:

| # | Condition | Proposed fare | Reason text |
| --- | --- | --- | --- |
| 1 | days <= 7 and seat factor >= 0.85 | price + 0.35 x (ceiling - price) | High seat factor close to departure |
| 2 | days <= 7 and seat factor <= 0.40 | price x (1 - 0.12) | Low seat factor close to departure |
| 3 | behind pace and price > rival median | price x (1 - step) | Behind pace and above the median |
| 4 | behind pace and days <= 3 | price x (1 - 0.02) | Behind pace close to departure |
| 5 | behind pace (otherwise) | price (hold) | Keep the fare while bookings can catch up |
| 6 | ahead of pace and price <= rival median | price x (1 + step) | Ahead of pace and at or below the median |
| 7 | anything else | price (hold) | Hold |

The result is then rounded and clipped by the guardrails. The API returns one advisory first quote. In the Simulated policy study the same function is reapplied each simulated day, using the simulated rival median from day 2 onward (`src/pricing/rl/evaluate.py`, `_episode_result`).

## Worked examples (demo flights, baseline scenario)

The values below are taken from section 7 of [NUMBERS.md](NUMBERS.md). The seat factors are **Simulated**. All three flights depart on 10 January 2027 with a rival median of PKR 27,509 and guardrails of PKR 20,942 to 44,875.

- **A, PK-369 at 16:30.** Fare PKR 29,746 (price index 1.081). Seat factor 4.7% against 15.2% expected, a gap of −0.106, so it is **behind** pace. The fare is above the median, so row 3 applies. The step is max(0.04, 0.106 x 0.35 = 0.037) = 0.04, giving 29,746 x 0.96 = **PKR 28,556 (−4.00%)**.
- **B, PK-301 at 10:00.** Fare PKR 24,736 (price index 0.899). Seat factor 46.0% against 15.7% expected, a gap of +0.303, so it is **ahead** of pace. The fare is at or below the median, so row 6 applies. The step is min(0.12, 0.303 x 0.35 = 0.1062) = 0.1062, giving 24,736 x 1.1062 = **PKR 27,364 (+10.62%)**.
- **C, PK-309 at 19:00.** Fare PKR 29,746. Seat factor 12.7% against 15.1% expected, a gap of −0.024, which is within ±0.08, so it is **on pace**. Row 7 applies: **hold at PKR 29,746**.

## Honest notes

- **Time enters only indirectly.** It works through the expected booking curve (what "on pace" means at each lead time), through the reference (expected) fare that sets the guardrails, and through the 7-day and 3-day near-departure branches. There is no separate term that raises fares as departure approaches.
- **The weights are hand-set, not learned.** Every threshold, step and curve point is a configured assumption marked `ASSUMPTION` in `config/config.yaml`. None was fitted to data, because there is no real load data.
- **The separate "time-based" policy is only a baseline.** It raises the reference fare by up to 10% within 7 days of departure. It is a comparison in the study, not part of this rule.
- **Some behaviour is conservative by design and debatable.**
  - A flight that is ahead of pace but already priced above the rival median is held, not raised. That includes a full flight four weeks out.
  - When the guardrails move the price, the explanation adds "Guardrails moved the advisory price", but the rule's own reason line still describes the unclipped proposal.
- **The evidence for the rule is Simulated and demand-dependent.** It wins at the configured demand level but not at half or a quarter of the arrival rate, and a hindsight flat 1.25x price ties it (sections 3 and 5 of [NUMBERS.md](NUMBERS.md)).
