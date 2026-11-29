# PIA seat-factor policy comparison

**Advisory policy: Seat factor.** Q-learning failed the promotion requirement to beat every comparator under all three demand settings.

| Simulated split | Flight options | Departure range | Episodes |
| --- | ---: | --- | ---: |
| Training | 65 | 2026-11-21 to 2026-12-12 | 12,000 |
| Tuning | 20 | 2026-12-13 to 2026-12-19 | 1,000 |
| Held out | 25 | 2026-12-20 to 2026-12-27 | 1,000 |

Each flight contributes one baggage option, preferring no checked baggage. The held-out departures are also outside the fare model's training dates. Each policy sees the same seeded arrival and rival-price paths in each condition. The first decision uses the observed rival reference if available. The remaining days use seeded model-based rival prices. Future bookings start at the latest eligible scrape. Opening seats use real readings available as of that scrape or a seeded Poisson replay of the assumed booking curve. Held-out opening sources: simulated 25. Held-out booking windows ranged from 23.9 to 30.3 days. Long windows and the assumed arrival rates can lead to near-full simulated flights.

The fixed rule searches 0.70× to 1.50× in 0.05× steps on the tuning flights; it selected **1.00× of the initial listed fare**. It holds that bounded price through departure. Random is a control. If the Q-learning policy fails the comparison, the best deterministic baseline is served.

Tabular Q-learning estimates the value of each price action from lead time, seat factor, booking pace, price versus the median, and weekday. The seat-factor rule uses those booking signals and the public market position. Daily reward is simulated ticket revenue on new bookings. Guardrails apply to all tested quotes; the advisory API offers the first price only and requires analyst review.

Mean revenue is simulated ticket receipts per episode, before expenses. SD describes spread across episodes. Load is simulated seats sold divided by capacity, averaged over episodes. The paired win rate is the share of the same episodes where Q-learning earned strictly more than the strongest comparator for that sensitivity.

## Simulated Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 4,073,634 | 249,200 | 149.4 | 99.6% |
| Time-based | 3,893,827 | 262,864 | 150.0 | 100.0% |
| Index to median | 3,810,015 | 258,856 | 150.0 | 100.0% |
| Keep current | 3,715,192 | 349,336 | 144.6 | 96.4% |
| Fixed multiplier | 3,715,192 | 349,336 | 144.6 | 96.4% |
| Match lowest | 3,684,039 | 265,604 | 150.0 | 100.0% |
| Random control | 3,535,972 | 570,463 | 142.4 | 95.0% |
| Q-learning | 3,526,680 | 446,803 | 142.2 | 94.8% |

Best Simulated policy: **Seat factor**. Q-learning versus Seat factor: **PKR -546,954 (-13.43%)** in mean Simulated revenue; Simulated paired win rate **2.0%**.

## Simulated Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 4,108,008 | 278,350 | 149.4 | 99.6% |
| Time-based | 3,894,156 | 262,995 | 150.0 | 100.0% |
| Keep current | 3,847,085 | 367,168 | 147.9 | 98.6% |
| Fixed multiplier | 3,847,085 | 367,168 | 147.9 | 98.6% |
| Index to median | 3,810,407 | 259,018 | 150.0 | 100.0% |
| Random control | 3,744,956 | 614,033 | 146.9 | 98.0% |
| Q-learning | 3,695,699 | 349,082 | 146.9 | 97.9% |
| Match lowest | 3,687,635 | 264,961 | 150.0 | 100.0% |

Best Simulated policy: **Seat factor**. Q-learning versus Seat factor: **PKR -412,309 (-10.04%)** in mean Simulated revenue; Simulated paired win rate **4.7%**.

## Simulated Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 4,034,051 | 283,356 | 148.6 | 99.1% |
| Time-based | 3,893,550 | 262,783 | 150.0 | 100.0% |
| Index to median | 3,809,572 | 258,751 | 150.0 | 100.0% |
| Match lowest | 3,680,524 | 266,488 | 150.0 | 100.0% |
| Keep current | 3,599,623 | 525,233 | 141.8 | 94.5% |
| Fixed multiplier | 3,599,623 | 525,233 | 141.8 | 94.5% |
| Q-learning | 3,366,940 | 734,437 | 138.2 | 92.1% |
| Random control | 3,344,143 | 626,584 | 138.2 | 92.1% |

Best Simulated policy: **Seat factor**. Q-learning versus Seat factor: **PKR -667,110 (-16.54%)** in mean Simulated revenue; Simulated paired win rate **3.3%**.

[Simulated performance and sensitivity plots](seat_factor_policy_comparison.png) · [Demand diagnostics](seat_factor_curve.md) · [Flights needing actual capacities](pia_capacity_needed.csv)

Results depend on the given PIA routes, held-out flights, configured capacity, and the hypothetical booking response. Public listings provide no actual sales, demand or seat inventory. `150` is the default capacity assumption. Supply exact capacities by route and flight ID when possible. Phase 6 remains documented separately in [its original report](rl_results.md).
