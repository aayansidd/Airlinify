# PIA seat-factor variation

**Default advisory policy · Seat factor.** The results come from 1,000 matched Simulated runs per condition on 25 held-out flights departing 2026-12-20 to 2026-12-27.

Opening bookings use a seeded flight effect, weekend and configured peak effects, correlated daily shocks and a logistic response to fare divided by market reference. The representative listed fare and market median at the first quote stand in for the unavailable earlier price path. The run used 0 configured peak dates. Price premiums can depress occupancy even close to departure. These mixes are hypothetical.

The expected curve is independent. The existing ±8 percentage-point band is retained because the baseline replay produces all three pace classes.

| Simulated scenario | Flights | Ahead | On pace | Behind | Seat-factor rule decreases / holds / increases |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline (default spread) | 110 | 17 (15.5%) | 28 (25.5%) | 65 (59.1%) | 59 / 34 / 17 |
| High variation | 110 | 20 (18.2%) | 22 (20.0%) | 68 (61.8%) | 61 / 31 / 18 |
| Stress test | 110 | 23 (20.9%) | 15 (13.6%) | 72 (65.5%) | 61 / 31 / 18 |

| Simulated scenario | Days out | Flights | Min seat factor | Median | Max |
| --- | --- | ---: | ---: | ---: | ---: |
| Baseline (default spread) | 0–<7 | 38 | 0.0% | 26.3% | 100.0% |
| Baseline (default spread) | 7–<14 | 21 | 6.7% | 33.3% | 70.0% |
| Baseline (default spread) | 14–<21 | 21 | 0.0% | 32.0% | 75.3% |
| Baseline (default spread) | 21–<30 | 28 | 6.7% | 17.7% | 49.3% |
| Baseline (default spread) | 30+ | 2 | 13.3% | 15.3% | 17.3% |
| High variation | 0–<7 | 38 | 0.0% | 20.7% | 100.0% |
| High variation | 7–<14 | 21 | 6.7% | 26.7% | 81.3% |
| High variation | 14–<21 | 21 | 2.0% | 25.3% | 80.7% |
| High variation | 21–<30 | 28 | 4.0% | 18.0% | 47.3% |
| High variation | 30+ | 2 | 11.3% | 15.0% | 18.7% |
| Stress test | 0–<7 | 38 | 0.0% | 13.3% | 100.0% |
| Stress test | 7–<14 | 21 | 4.7% | 22.7% | 90.0% |
| Stress test | 14–<21 | 21 | 0.0% | 22.0% | 89.3% |
| Stress test | 21–<30 | 28 | 3.3% | 18.0% | 52.0% |
| Stress test | 30+ | 2 | 2.0% | 13.0% | 24.0% |

## Held-out policy winners

| Simulated scenario | Sensitivity | Winner | Mean Simulated revenue (PKR) | Advisory at configured sensitivity |
| --- | --- | --- | ---: | --- |
| Baseline (default spread) | Configured sensitivity | Seat factor | 3,917,872 | Seat factor |
| Baseline (default spread) | Sensitivity -30% | Seat factor | 3,929,838 | Seat factor |
| Baseline (default spread) | Sensitivity +30% | Seat factor | 3,886,566 | Seat factor |
| High variation | Configured sensitivity | Seat factor | 3,910,067 | Seat factor |
| High variation | Sensitivity -30% | Seat factor | 3,933,048 | Seat factor |
| High variation | Sensitivity +30% | Seat factor | 3,877,605 | Seat factor |
| Stress test | Configured sensitivity | Seat factor | 3,870,482 | Seat factor |
| Stress test | Sensitivity -30% | Seat factor | 3,901,068 | Seat factor |
| Stress test | Sensitivity +30% | Seat factor | 3,837,804 | Seat factor |

Opening seats are held fixed within each scenario while future price sensitivity varies. The same sampled flights and seeded future market paths are shared across policies. Timely DCS or Manual readings take priority. The flat multiplier is retuned on separate flights within each scenario. Q-learning has seat factor and pace in its state and was retrained for each scenario. It serves only if it beats all comparators at all three sensitivities. Random is a control. Guardrails apply throughout. Revenue counts simulated receipts on new bookings before expenses.

[Simulated policy plot](seat_factor_variation.png) · [Behaviour test](recommendation_behaviour.md) · [Previous Phase 6.5 comparison](seat_factor_results.md)

### Baseline (default spread) · Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,917,872 | 425,140 | 149.7 | 99.8% |
| Time-based | 3,727,091 | 456,190 | 150.0 | 100.0% |
| Index to median | 3,644,860 | 441,188 | 150.0 | 100.0% |
| Match lowest | 3,523,412 | 431,943 | 150.0 | 100.0% |
| Keep current | 3,521,343 | 553,953 | 143.0 | 95.3% |
| Q-learning | 3,477,043 | 544,398 | 148.3 | 98.9% |
| Fixed multiplier (0.95×) | 3,437,827 | 554,856 | 145.4 | 96.9% |
| Random control | 3,366,919 | 651,730 | 141.8 | 94.6% |

### Baseline (default spread) · Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,929,838 | 445,040 | 149.9 | 100.0% |
| Time-based | 3,727,467 | 456,295 | 150.0 | 100.0% |
| Keep current | 3,658,171 | 618,871 | 146.4 | 97.6% |
| Index to median | 3,645,311 | 441,167 | 150.0 | 100.0% |
| Random control | 3,561,888 | 717,630 | 146.0 | 97.4% |
| Fixed multiplier (0.95×) | 3,539,505 | 670,088 | 148.0 | 98.7% |
| Q-learning | 3,528,458 | 600,689 | 149.5 | 99.7% |
| Match lowest | 3,527,040 | 432,173 | 150.0 | 100.0% |

### Baseline (default spread) · Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,886,566 | 417,238 | 148.8 | 99.2% |
| Time-based | 3,726,725 | 456,112 | 150.0 | 100.0% |
| Index to median | 3,644,510 | 441,164 | 150.0 | 100.0% |
| Match lowest | 3,519,897 | 432,059 | 150.0 | 100.0% |
| Keep current | 3,404,107 | 642,611 | 140.1 | 93.4% |
| Q-learning | 3,401,178 | 516,106 | 145.6 | 97.1% |
| Fixed multiplier (0.95×) | 3,338,687 | 532,548 | 142.8 | 95.2% |
| Random control | 3,187,881 | 674,681 | 137.8 | 91.9% |

### High variation · Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,910,067 | 465,091 | 149.3 | 99.5% |
| Time-based | 3,730,790 | 526,044 | 150.0 | 100.0% |
| Index to median | 3,647,985 | 509,080 | 150.0 | 100.0% |
| Keep current | 3,547,595 | 616,712 | 143.8 | 95.9% |
| Match lowest | 3,526,445 | 493,773 | 150.0 | 100.0% |
| Q-learning | 3,480,983 | 568,379 | 148.1 | 98.7% |
| Fixed multiplier (0.95×) | 3,460,007 | 603,513 | 146.2 | 97.4% |
| Random control | 3,373,378 | 671,964 | 142.1 | 94.7% |

### High variation · Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,933,048 | 479,694 | 149.8 | 99.9% |
| Time-based | 3,731,147 | 526,060 | 150.0 | 100.0% |
| Keep current | 3,678,430 | 661,706 | 147.0 | 98.0% |
| Index to median | 3,648,250 | 508,965 | 150.0 | 100.0% |
| Random control | 3,564,510 | 735,080 | 146.2 | 97.5% |
| Fixed multiplier (0.95×) | 3,548,694 | 691,301 | 148.4 | 98.9% |
| Match lowest | 3,530,028 | 494,059 | 150.0 | 100.0% |
| Q-learning | 3,528,576 | 635,460 | 149.0 | 99.4% |

### High variation · Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,877,605 | 454,803 | 148.7 | 99.2% |
| Time-based | 3,730,321 | 525,874 | 150.0 | 100.0% |
| Index to median | 3,647,705 | 509,102 | 150.0 | 100.0% |
| Match lowest | 3,522,846 | 493,424 | 150.0 | 100.0% |
| Q-learning | 3,435,052 | 532,606 | 147.9 | 98.6% |
| Keep current | 3,428,371 | 699,044 | 140.9 | 93.9% |
| Fixed multiplier (0.95×) | 3,365,548 | 594,589 | 143.7 | 95.8% |
| Random control | 3,196,509 | 694,877 | 138.1 | 92.1% |

### Stress test · Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,870,482 | 617,385 | 149.2 | 99.5% |
| Time-based | 3,703,119 | 672,548 | 149.9 | 100.0% |
| Index to median | 3,621,885 | 654,173 | 150.0 | 100.0% |
| Q-learning | 3,564,454 | 755,291 | 149.6 | 99.7% |
| Keep current | 3,542,979 | 756,289 | 144.3 | 96.2% |
| Match lowest | 3,500,923 | 635,605 | 150.0 | 100.0% |
| Fixed multiplier (0.95×) | 3,456,233 | 734,689 | 146.6 | 97.8% |
| Random control | 3,354,489 | 769,399 | 142.2 | 94.8% |

### Stress test · Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,901,068 | 629,873 | 149.7 | 99.8% |
| Time-based | 3,703,705 | 672,770 | 150.0 | 100.0% |
| Keep current | 3,673,322 | 793,978 | 147.5 | 98.3% |
| Index to median | 3,622,174 | 654,035 | 150.0 | 100.0% |
| Q-learning | 3,605,901 | 779,584 | 149.9 | 99.9% |
| Random control | 3,546,971 | 837,448 | 146.4 | 97.6% |
| Fixed multiplier (0.95×) | 3,541,480 | 803,805 | 148.8 | 99.2% |
| Match lowest | 3,504,544 | 636,020 | 150.0 | 100.0% |

### Stress test · Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD | Mean Simulated seats at departure | Mean Simulated seat factor |
| --- | ---: | ---: | ---: | ---: |
| Seat factor | 3,837,804 | 611,108 | 148.6 | 99.1% |
| Time-based | 3,702,580 | 672,335 | 149.9 | 100.0% |
| Index to median | 3,621,466 | 654,178 | 150.0 | 100.0% |
| Q-learning | 3,530,975 | 739,779 | 149.6 | 99.8% |
| Match lowest | 3,497,297 | 635,453 | 150.0 | 100.0% |
| Keep current | 3,424,146 | 824,324 | 141.3 | 94.2% |
| Fixed multiplier (0.95×) | 3,362,431 | 727,599 | 144.2 | 96.1% |
| Random control | 3,175,800 | 778,376 | 138.2 | 92.1% |
