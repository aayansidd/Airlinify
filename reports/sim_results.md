# PIA simulated pricing policy comparison

1,000 seeded **simulated** episodes sampled from 169 eligible PIA flights. Each flight contributes one baggage class, preferring no checked baggage. Each policy quotes once within the guardrails at the latest eligible public snapshot and holds that price through departure. The same random draws are shared across policies and sensitivity settings.

Among these four fixed-quote rules, **time_based** has the highest Simulated mean revenue under the configured assumptions. This is the Phase 5 comparison only. The API serves the policy chosen by the later held-out study (seat factor in the baseline scenario); see [seat_factor_variation.md](seat_factor_variation.md).

## Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |
| --- | ---: | ---: | ---: |
| keep_current | 1,378,772.37 | 1,641,659.13 | 31.4% |
| match_lowest | 1,368,122.08 | 1,528,373.84 | 35.8% |
| market_index | 1,446,579.75 | 1,708,312.30 | 32.7% |
| time_based | 1,446,925.96 | 1,725,550.07 | 31.9% |

Highest simulated mean revenue: **time_based**.

## Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |
| --- | ---: | ---: | ---: |
| keep_current | 1,431,672.21 | 1,669,165.66 | 32.4% |
| match_lowest | 1,357,528.60 | 1,522,240.68 | 35.5% |
| market_index | 1,476,011.68 | 1,722,144.63 | 33.3% |
| time_based | 1,487,893.04 | 1,743,936.24 | 32.8% |

Highest simulated mean revenue: **time_based**.

## Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |
| --- | ---: | ---: | ---: |
| keep_current | 1,330,922.58 | 1,624,069.84 | 30.6% |
| match_lowest | 1,376,831.74 | 1,533,554.13 | 36.1% |
| market_index | 1,416,890.11 | 1,694,376.70 | 32.1% |
| time_based | 1,403,959.27 | 1,705,806.18 | 31.1% |

Highest simulated mean revenue: **market_index**.

**Sensitivity outcome.** The best policy changes.

## Simulated assumptions

Poisson arrivals rise linearly with elapsed booking-window days and receive a weekend multiplier. Purchases use a logistic probability based on quote divided by the simulated rival median, with elapsed-day urgency. Weekend departures have higher price sensitivity. Rival fares equal the model's expected fare plus seeded proportional Gaussian noise. Simulated bookings stop at capacity. Observed fares and the comparison benchmark remain public listings.

- `capacity` = `150`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `capacity_by_airline` = `{}`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `capacity_by_flight` = `{}`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `daily_arrival_rate` = `8.0`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `urgency` = `0.05`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `weekend_arrival_multiplier` = `1.15`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `price_sensitivity` = `3.0`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `leisure_sensitivity_multiplier` = `1.25`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `competitor_behavior` = `model_fare_plus_seeded_noise`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `competitor_noise_std` = `0.05`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `seed` = `42`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `purchase_intercept` = `0.0`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `evaluation_scenarios` = `1000`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `comparison_scenarios` = `256`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `sensitivity_change` = `0.3`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.
- `fallback_rival_count` = `1`. ASSUMPTION: no data behind this; calibrate with DCS loads if available.

Simulated revenue and load factors are hypothetical. The workbook provides no real bookings, loads, or revenue.
