# PIA simulated RL comparison

**Advisory policy: Fixed multiplier.** Q-learning failed the promotion requirement to beat every comparator under all three demand settings.

| Simulated split | Flight options | Departure range | Episodes |
| --- | ---: | --- | ---: |
| Training | 65 | 2026-11-21 to 2026-12-12 | 12,000 |
| Tuning | 20 | 2026-12-13 to 2026-12-19 | 1,000 |
| Held out | 25 | 2026-12-20 to 2026-12-27 | 1,000 |

Each flight contributes one baggage option, preferring no checked baggage. The held-out departures are also outside the fare model's training dates. Each policy sees the same seeded arrival and rival-price paths in each condition. The first decision uses the observed rival reference if available. The remaining days use seeded model-based rival prices. The actual booking window starts at the latest eligible scrape; the initial simulated inventory is the configured capacity. Held-out booking windows ranged from 23.9 to 30.3 days. Long windows and the assumed arrival rates can lead to near-full simulated flights.

The fixed rule searches 0.70× to 1.50× in 0.05× steps on the tuning flights; it selected **1.05× of the initial listed fare**. It holds that bounded price through departure. Random is a control. If the Q-learning policy fails the comparison, the best deterministic baseline is served.

Tabular Q-learning estimates the value of each price action from lead time, remaining inventory, price versus the median, and the booking day's weekday. Daily reward is the simulated ticket revenue. Guardrails apply to all tested quotes; the advisory API offers the first price only and requires analyst review.

Mean revenue is simulated ticket receipts per episode, before expenses. SD describes spread across episodes. Load is simulated seats sold divided by capacity, averaged over episodes. The paired win rate is the share of the same episodes where Q-learning earned strictly more than the strongest comparator for that sensitivity.

## Simulated Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |
| --- | ---: | ---: | ---: | ---: |
| Fixed multiplier | 4,895,011 | 429,097 | 147.3 | 98.2% |
| Q-learning | 4,731,553 | 510,650 | 148.4 | 98.9% |
| Keep current | 4,730,141 | 523,776 | 149.0 | 99.3% |
| Time-based | 4,710,955 | 164,443 | 150.0 | 100.0% |
| Random control | 4,623,255 | 761,186 | 148.1 | 98.7% |
| Index to median | 4,612,348 | 161,222 | 150.0 | 100.0% |
| Match lowest | 4,464,081 | 169,748 | 150.0 | 100.0% |

Best Simulated policy: **Fixed multiplier**. Q-learning versus Fixed multiplier: **PKR -163,459 (-3.34%)** in mean Simulated revenue; Simulated paired win rate **12.3%**.

## Simulated Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |
| --- | ---: | ---: | ---: | ---: |
| Fixed multiplier | 4,994,222 | 600,150 | 149.7 | 99.8% |
| Q-learning | 4,792,675 | 610,224 | 149.9 | 99.9% |
| Keep current | 4,766,402 | 590,384 | 149.9 | 99.9% |
| Random control | 4,711,350 | 848,865 | 149.7 | 99.8% |
| Time-based | 4,711,128 | 164,630 | 150.0 | 100.0% |
| Index to median | 4,612,625 | 161,404 | 150.0 | 100.0% |
| Match lowest | 4,466,802 | 169,744 | 150.0 | 100.0% |

Best Simulated policy: **Fixed multiplier**. Q-learning versus Fixed multiplier: **PKR -201,547 (-4.04%)** in mean Simulated revenue; Simulated paired win rate **3.9%**.

## Simulated Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated seats | Mean Simulated load |
| --- | ---: | ---: | ---: | ---: |
| Fixed multiplier | 4,753,542 | 334,436 | 144.0 | 96.0% |
| Time-based | 4,710,764 | 164,248 | 150.0 | 100.0% |
| Keep current | 4,629,892 | 366,533 | 146.6 | 97.7% |
| Index to median | 4,612,020 | 161,004 | 150.0 | 100.0% |
| Q-learning | 4,606,996 | 372,137 | 145.4 | 96.9% |
| Random control | 4,486,150 | 671,854 | 145.2 | 96.8% |
| Match lowest | 4,461,566 | 169,634 | 150.0 | 100.0% |

Best Simulated policy: **Fixed multiplier**. Q-learning versus Fixed multiplier: **PKR -146,546 (-3.08%)** in mean Simulated revenue; Simulated paired win rate **12.1%**.

[Simulated performance and sensitivity plots](rl_comparison.png)

Results depend on the given PIA routes, held-out flights, configured capacity, and the hypothetical booking response. Public listings provide no actual sales, demand or seat inventory. See the [simulator assumptions](sim_results.md#simulated-assumptions).
