# PIA simulated pricing policy comparison

1,000 seeded **simulated** episodes sampled from 110 eligible PIA flights. Each flight contributes one baggage class, preferring no checked baggage. Each policy quotes once within the guardrails at the latest eligible public snapshot and holds that price through departure. The same random draws are shared across policies and sensitivity settings.

The served policy is **time_based** under the configured simulated demand assumptions.

## Configured sensitivity

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |
| --- | ---: | ---: | ---: |
| keep_current | 2,311,065.89 | 1,905,126.05 | 50.6% |
| match_lowest | 2,104,419.17 | 1,570,057.41 | 57.3% |
| market_index | 2,289,273.62 | 1,778,965.17 | 55.1% |
| time_based | 2,317,053.41 | 1,813,862.40 | 54.5% |

Highest simulated mean revenue: **time_based**.

## Sensitivity -30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |
| --- | ---: | ---: | ---: |
| keep_current | 2,363,210.67 | 1,928,824.11 | 51.6% |
| match_lowest | 2,070,770.14 | 1,571,088.54 | 56.3% |
| market_index | 2,276,158.02 | 1,785,922.57 | 54.7% |
| time_based | 2,308,115.69 | 1,820,509.02 | 54.3% |

Highest simulated mean revenue: **keep_current**.

## Sensitivity +30%

| Policy | Mean Simulated revenue (PKR) | Simulated revenue SD (PKR) | Mean Simulated load factor |
| --- | ---: | ---: | ---: |
| keep_current | 2,247,897.30 | 1,867,664.67 | 49.5% |
| match_lowest | 2,133,616.89 | 1,567,834.72 | 58.2% |
| market_index | 2,302,402.33 | 1,772,972.77 | 55.4% |
| time_based | 2,324,231.18 | 1,807,583.34 | 54.7% |

Highest simulated mean revenue: **time_based**.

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
