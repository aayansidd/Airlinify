# PIA seat-factor variation

**Default advisory policy · Seat factor.** The results come from 1,000 matched Simulated runs per condition on 23 held-out flights departing 2027-01-05 to 2027-01-12.

Opening bookings use a seeded flight effect, weekend and configured peak effects, correlated daily shocks and a logistic response to fare divided by market reference. The representative listed fare and market median at the first quote stand in for the unavailable earlier price path. The run used 0 configured peak dates. Price premiums can depress occupancy even close to departure. These mixes are hypothetical.

The expected curve is independent. The existing ±8 percentage-point band is retained because the baseline replay produces all three pace classes.

| Simulated scenario | Flights | Ahead | On pace | Behind | Seat-factor rule decreases / holds / increases |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline (default spread) | 169 | 45 (26.6%) | 35 (20.7%) | 89 (52.7%) | 86 / 45 / 38 |
| High variation | 169 | 46 (27.2%) | 30 (17.8%) | 93 (55.0%) | 86 / 45 / 38 |
| Stress test | 169 | 44 (26.0%) | 16 (9.5%) | 109 (64.5%) | 89 / 42 / 38 |

| Simulated scenario | Days out | Flights | Min seat factor | Median | Max |
| --- | --- | ---: | ---: | ---: | ---: |
| Baseline (default spread) | 0–<7 | 97 | 0.0% | 42.0% | 100.0% |
| Baseline (default spread) | 7–<14 | 25 | 13.3% | 60.0% | 100.0% |
| Baseline (default spread) | 14–<21 | 21 | 6.0% | 38.7% | 84.7% |
| Baseline (default spread) | 21–<30 | 24 | 4.7% | 24.0% | 58.7% |
| Baseline (default spread) | 30+ | 2 | 8.0% | 12.7% | 17.3% |
| High variation | 0–<7 | 97 | 0.0% | 34.0% | 100.0% |
| High variation | 7–<14 | 25 | 10.0% | 64.7% | 100.0% |
| High variation | 14–<21 | 21 | 4.7% | 32.7% | 100.0% |
| High variation | 21–<30 | 24 | 3.3% | 23.7% | 78.0% |
| High variation | 30+ | 2 | 6.7% | 9.7% | 12.7% |
| Stress test | 0–<7 | 97 | 0.0% | 24.0% | 100.0% |
| Stress test | 7–<14 | 25 | 4.0% | 58.0% | 100.0% |
| Stress test | 14–<21 | 21 | 1.3% | 22.0% | 100.0% |
| Stress test | 21–<30 | 24 | 3.3% | 19.3% | 88.7% |
| Stress test | 30+ | 2 | 4.0% | 7.3% | 10.7% |

## Held-out policy winners

| Simulated scenario | Sensitivity | Winner | Mean Simulated revenue (PKR) | Advisory at configured sensitivity |
| --- | --- | --- | ---: | --- |
| Baseline (default spread) | Configured sensitivity | Seat factor | 3,397,712 | Seat factor |
| Baseline (default spread) | Sensitivity -30% | Seat factor | 3,377,944 | Seat factor |
| Baseline (default spread) | Sensitivity +30% | Seat factor | 3,397,996 | Seat factor |
| High variation | Configured sensitivity | Seat factor | 3,392,071 | Seat factor |
| High variation | Sensitivity -30% | Seat factor | 3,368,661 | Seat factor |
| High variation | Sensitivity +30% | Seat factor | 3,394,603 | Seat factor |
| Stress test | Configured sensitivity | Time-based | 3,415,763 | Time-based |
| Stress test | Sensitivity -30% | Time-based | 3,416,758 | Time-based |
| Stress test | Sensitivity +30% | Time-based | 3,414,531 | Time-based |

Opening seats are held fixed within each scenario while future price sensitivity varies. The same sampled flights and seeded future market paths are shared across policies. Timely DCS or Manual readings take priority. The flat multiplier is retuned on separate flights within each scenario. Q-learning has seat factor and pace in its state and was retrained for each scenario. It serves only if it beats all comparators at all three sensitivities. Random is a control. Guardrails apply throughout. Revenue counts simulated receipts on new bookings before expenses.

[Simulated policy plot](seat_factor_variation.png) · [Behaviour test](recommendation_behaviour.md)

### Baseline (default spread) · Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seat factor | 3,397,712 | 19,048 | 602,058 | 150.0 | 100.0% |
| Time-based | 3,294,564 | 20,979 | 663,078 | 150.0 | 100.0% |
| Index to median | 3,224,318 | 20,496 | 647,824 | 150.0 | 100.0% |
| Match lowest | 3,125,165 | 20,178 | 637,780 | 150.0 | 100.0% |
| Keep current | 2,893,628 | 21,772 | 688,142 | 150.0 | 100.0% |
| Random control | 2,868,577 | 22,162 | 700,481 | 148.1 | 98.7% |
| Q-learning | 2,867,940 | 20,864 | 659,443 | 150.0 | 100.0% |
| Fixed multiplier (0.90×) | 2,604,225 | 19,594 | 619,319 | 150.0 | 100.0% |

### Baseline (default spread) · Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seat factor | 3,377,944 | 18,832 | 595,215 | 150.0 | 100.0% |
| Time-based | 3,295,186 | 20,993 | 663,517 | 150.0 | 100.0% |
| Index to median | 3,224,963 | 20,507 | 648,151 | 150.0 | 100.0% |
| Match lowest | 3,128,644 | 20,188 | 638,080 | 150.0 | 100.0% |
| Random control | 2,938,569 | 24,210 | 765,213 | 149.4 | 99.6% |
| Keep current | 2,893,628 | 21,772 | 688,142 | 150.0 | 100.0% |
| Q-learning | 2,867,756 | 20,910 | 660,888 | 150.0 | 100.0% |
| Fixed multiplier (0.90×) | 2,604,225 | 19,594 | 619,319 | 150.0 | 100.0% |

### Baseline (default spread) · Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seat factor | 3,397,996 | 19,010 | 600,863 | 149.5 | 99.6% |
| Time-based | 3,293,874 | 20,964 | 662,603 | 150.0 | 100.0% |
| Index to median | 3,223,690 | 20,480 | 647,303 | 150.0 | 100.0% |
| Match lowest | 3,121,993 | 20,166 | 637,371 | 150.0 | 100.0% |
| Keep current | 2,893,628 | 21,772 | 688,142 | 150.0 | 100.0% |
| Q-learning | 2,867,479 | 20,889 | 660,246 | 150.0 | 100.0% |
| Random control | 2,798,648 | 21,090 | 666,601 | 146.6 | 97.7% |
| Fixed multiplier (0.90×) | 2,604,225 | 19,594 | 619,319 | 150.0 | 100.0% |

### High variation · Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seat factor | 3,392,071 | 23,157 | 731,924 | 150.0 | 100.0% |
| Time-based | 3,327,489 | 25,176 | 795,733 | 150.0 | 100.0% |
| Index to median | 3,255,063 | 24,585 | 777,064 | 150.0 | 100.0% |
| Match lowest | 3,155,071 | 24,132 | 762,745 | 150.0 | 100.0% |
| Keep current | 2,916,717 | 24,097 | 761,635 | 150.0 | 100.0% |
| Random control | 2,892,537 | 24,919 | 787,614 | 148.0 | 98.6% |
| Q-learning | 2,891,601 | 23,166 | 732,202 | 150.0 | 100.0% |
| Fixed multiplier (0.90×) | 2,625,005 | 21,687 | 685,462 | 150.0 | 100.0% |

### High variation · Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seat factor | 3,368,661 | 22,899 | 723,773 | 150.0 | 100.0% |
| Time-based | 3,328,091 | 25,188 | 796,132 | 150.0 | 100.0% |
| Index to median | 3,255,750 | 24,596 | 777,410 | 150.0 | 100.0% |
| Match lowest | 3,158,551 | 24,140 | 762,989 | 150.0 | 100.0% |
| Random control | 2,965,048 | 26,877 | 849,515 | 149.4 | 99.6% |
| Keep current | 2,916,717 | 24,097 | 761,635 | 150.0 | 100.0% |
| Q-learning | 2,891,697 | 23,117 | 730,650 | 150.0 | 100.0% |
| Fixed multiplier (0.90×) | 2,625,005 | 21,687 | 685,462 | 150.0 | 100.0% |

### High variation · Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Seat factor | 3,394,603 | 23,250 | 734,852 | 149.4 | 99.6% |
| Time-based | 3,326,808 | 25,162 | 795,308 | 150.0 | 100.0% |
| Index to median | 3,254,406 | 24,569 | 776,554 | 150.0 | 100.0% |
| Match lowest | 3,151,930 | 24,119 | 762,325 | 150.0 | 100.0% |
| Keep current | 2,916,717 | 24,097 | 761,635 | 150.0 | 100.0% |
| Q-learning | 2,891,382 | 23,178 | 732,594 | 150.0 | 100.0% |
| Random control | 2,822,000 | 23,930 | 756,353 | 146.5 | 97.6% |
| Fixed multiplier (0.90×) | 2,625,005 | 21,687 | 685,462 | 150.0 | 100.0% |

### Stress test · Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Time-based | 3,415,763 | 32,221 | 1,018,422 | 149.9 | 99.9% |
| Seat factor | 3,391,435 | 29,378 | 928,563 | 150.0 | 100.0% |
| Index to median | 3,339,184 | 31,428 | 993,355 | 150.0 | 100.0% |
| Match lowest | 3,236,922 | 30,739 | 971,571 | 150.0 | 100.0% |
| Q-learning | 3,001,941 | 29,556 | 934,162 | 150.0 | 100.0% |
| Keep current | 2,988,854 | 29,195 | 922,781 | 150.0 | 100.0% |
| Random control | 2,955,142 | 29,899 | 945,003 | 147.5 | 98.4% |
| Fixed multiplier (0.85×) | 2,540,552 | 24,816 | 784,363 | 150.0 | 100.0% |

### Stress test · Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Time-based | 3,416,758 | 32,236 | 1,018,892 | 149.9 | 100.0% |
| Seat factor | 3,367,447 | 29,059 | 918,461 | 150.0 | 100.0% |
| Index to median | 3,339,681 | 31,435 | 993,555 | 150.0 | 100.0% |
| Match lowest | 3,240,434 | 30,751 | 971,944 | 150.0 | 100.0% |
| Random control | 3,033,881 | 31,786 | 1,004,654 | 149.1 | 99.4% |
| Q-learning | 3,009,955 | 29,736 | 939,865 | 150.0 | 100.0% |
| Keep current | 2,988,854 | 29,195 | 922,781 | 150.0 | 100.0% |
| Fixed multiplier (0.85×) | 2,540,552 | 24,816 | 784,363 | 150.0 | 100.0% |

### Stress test · Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Standard error (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: | ---: |
| Time-based | 3,414,531 | 32,202 | 1,017,798 | 149.9 | 99.9% |
| Seat factor | 3,398,869 | 29,579 | 934,901 | 149.5 | 99.6% |
| Index to median | 3,338,456 | 31,416 | 992,955 | 150.0 | 100.0% |
| Match lowest | 3,233,722 | 30,730 | 971,283 | 150.0 | 100.0% |
| Q-learning | 2,995,777 | 29,347 | 927,572 | 149.9 | 99.9% |
| Keep current | 2,988,854 | 29,195 | 922,781 | 150.0 | 100.0% |
| Random control | 2,881,578 | 29,009 | 916,873 | 146.0 | 97.3% |
| Fixed multiplier (0.85×) | 2,540,552 | 24,816 | 784,363 | 150.0 | 100.0% |

<!-- demand-sensitivity:start -->
## Demand-level sensitivity (Simulated, baseline scenario)

Same held-out flights, seeds and 1,000 episodes per level; only `simulator.daily_arrival_rate` is scaled. Mean Simulated revenue in PKR millions, with mean load factor in brackets.

| Policy | Configured demand (x1) | Half the arrival rate (x0.5) | Quarter of the arrival rate (x0.25) |
| --- | ---: | ---: | ---: |
| Seat factor | 3.398 (100%) | 2.723 (90%) | 1.437 (63%) |
| Time-based | 3.295 (100%) | 2.698 (86%) | 1.396 (57%) |
| Index to median | 3.224 (100%) | 2.738 (89%) | 1.438 (59%) |
| Match lowest | 3.125 (100%) | 2.749 (91%) | 1.467 (61%) |
| Keep current | 2.894 (100%) | 2.618 (94%) | 1.492 (65%) |
| Random control | 2.869 (99%) | 2.458 (89%) | 1.371 (62%) |
| Q-learning | 2.868 (100%) | 2.602 (93%) | 1.479 (64%) |
| Flat multiplier (tuned) | 2.604 (100%) | 2.335 (99%) | 1.471 (73%) |
| **Winner** | **Seat factor** | **Match lowest** | **Keep current** |
| Seat factor rank (of 8) | 1 | 3 | 6 |

The ranking depends on the assumed demand level; at the configured level nearly every flight sells out, so the policy that charges the most wins; only real load data can choose the right level.

At the configured level a flat 1.25x price chosen in hindsight on the held-out flights earns PKR 3,384,426, a statistical tie with seat factor (difference -13,286, 95% interval -31,987 to 5,414). It uses held-out information, so it is a bound, not a competitor.

<!-- demand-sensitivity:end -->
