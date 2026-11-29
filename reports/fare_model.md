# Fare model evaluation

Model version `fare-v2-067024841f40-7d` predicts the log of listed domestic fares and converts back to PKR.
Departure holdout starts 2026-12-20. Scrape holdout starts 2026-11-26.
Training uses 11,549 fares from 381 flights. The holdout uses 340 fares from 94 flights. Separate departure and scrape windows leave 3,762 observations outside both partitions.

Lowest overall holdout MAE was **LightGBM** at PKR 2,150.38.
Real seat-factor feature: **use_load_in_fare_model is false**. 0 distinct real training snapshots were available against a minimum of 200. Only DCS and manual readings known by each fare scrape are eligible. A count needs reported or configured capacity. Simulated readings and scraper hints are excluded.

| Airline | Model | Fares | MAE (PKR) | RMSE (PKR) | MAPE | R² |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Overall | Airline × baggage median | 340 | 4,563.75 | 5,219.29 | 13.58% | -1.106 |
| Overall | Airline × baggage × lead-time median | 340 | 2,543.23 | 3,726.47 | 7.33% | -0.074 |
| Overall | LightGBM | 340 | 2,150.38 | 3,048.21 | 6.28% | 0.282 |
| AirSial | Airline × baggage median | 96 | 4,985.83 | 5,142.33 | 15.25% | -5.013 |
| AirSial | Airline × baggage × lead-time median | 96 | 4,365.83 | 4,543.73 | 13.34% | -3.695 |
| AirSial | LightGBM | 96 | 2,406.65 | 2,832.94 | 7.28% | -0.825 |
| Airblue | Airline × baggage median | 72 | 4,193.06 | 4,522.61 | 13.85% | -4.479 |
| Airblue | Airline × baggage × lead-time median | 72 | 826.39 | 1,844.85 | 2.48% | 0.088 |
| Airblue | LightGBM | 72 | 1,360.41 | 1,960.55 | 4.37% | -0.030 |
| Fly Jinnah | Airline × baggage median | 106 | 5,306.32 | 5,719.53 | 15.12% | -2.222 |
| Fly Jinnah | Airline × baggage × lead-time median | 106 | 1,852.98 | 2,816.28 | 5.06% | 0.219 |
| Fly Jinnah | LightGBM | 106 | 1,655.10 | 2,299.62 | 4.58% | 0.479 |
| PIA | Airline × baggage median | 63 | 3,190.11 | 5,288.24 | 8.28% | -0.191 |
| PIA | Airline × baggage × lead-time median | 63 | 2,888.49 | 5,090.33 | 7.42% | -0.104 |
| PIA | LightGBM | 63 | 3,404.04 | 4,879.64 | 9.34% | -0.014 |
| SouthAir | Airline × baggage median | 3 | 2,562.33 | 2,662.93 | 9.93% | -9.884 |
| SouthAir | Airline × baggage × lead-time median | 3 | 2,562.33 | 2,662.93 | 9.93% | -9.884 |
| SouthAir | LightGBM | 3 | 4,081.93 | 4,134.52 | 15.68% | -25.237 |

A single scrape day would confound lead time with departure date completely. The available scrape dates give a limited, observational lead-time signal. Airline and baggage allowance are intertwined. The model estimates listed fares. Domestic airline names are used as a proxy for direct service.

[Feature importance on the holdout](fare_importance.png)
