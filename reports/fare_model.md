# Fare model evaluation

Model version `fare-v2-7b8d493d556f-20d-baseline` predicts the log of listed domestic fares and converts back to PKR.
Departure holdout starts 2027-01-05. Scrape holdout starts 2026-12-12.
Training uses 25,820 fares from 663 flights. The holdout uses 1,749 fares from 108 flights. Separate departure and scrape windows leave 6,302 observations outside both partitions.

Lowest overall holdout MAE was **Airline A- baggage A- lead-time median** at PKR 2,685.69.
**Served fare model (guardrails, recommender and simulator): Airline A- baggage A- lead-time median.** It is the candidate with the lowest overall holdout MAE. LightGBM is trained and reported but is served only if it wins. The feature-importance plot describes LightGBM.
Real seat-factor feature: **use_load_in_fare_model is false**. 0 distinct real training snapshots were available against a minimum of 200. Only DCS and manual readings known by each fare scrape are eligible. A count needs reported or configured capacity. Simulated readings and scraper hints are excluded.

| Airline | Model | Fares | MAE (PKR) | RMSE (PKR) | MAPE | R² |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Overall | Airline A- baggage median | 1,749 | 3,329.40 | 4,397.28 | 10.84% | -0.145 |
| Overall | Airline A- baggage A- lead-time median | 1,749 | 2,685.69 | 3,461.24 | 9.19% | 0.290 |
| Overall | LightGBM | 1,749 | 3,441.34 | 4,222.94 | 11.90% | -0.056 |
| AirSial | Airline A- baggage median | 528 | 5,382.73 | 6,395.60 | 15.16% | -1.775 |
| AirSial | Airline A- baggage A- lead-time median | 528 | 3,015.45 | 3,833.35 | 8.73% | 0.003 |
| AirSial | LightGBM | 528 | 3,274.78 | 3,831.64 | 9.61% | 0.004 |
| Airblue | Airline A- baggage median | 381 | 1,902.36 | 2,318.86 | 7.33% | -0.614 |
| Airblue | Airline A- baggage A- lead-time median | 381 | 1,902.36 | 2,318.86 | 7.33% | -0.614 |
| Airblue | LightGBM | 381 | 2,638.08 | 3,023.23 | 10.05% | -1.744 |
| Fly Jinnah | Airline A- baggage median | 483 | 1,883.20 | 2,610.53 | 6.39% | 0.455 |
| Fly Jinnah | Airline A- baggage A- lead-time median | 483 | 2,119.54 | 2,944.95 | 7.35% | 0.306 |
| Fly Jinnah | LightGBM | 483 | 2,740.89 | 3,518.45 | 9.44% | 0.009 |
| PIA | Airline A- baggage median | 354 | 3,804.12 | 4,408.96 | 14.34% | -1.434 |
| PIA | Airline A- baggage A- lead-time median | 354 | 3,832.12 | 4,433.14 | 14.44% | -1.460 |
| PIA | LightGBM | 354 | 5,531.82 | 6,282.89 | 20.76% | -3.942 |
| SouthAir | Airline A- baggage median | 3 | 0.00 | 0.00 | 0.00% | 1.000 |
| SouthAir | Airline A- baggage A- lead-time median | 3 | 0.00 | 0.00 | 0.00% | 1.000 |
| SouthAir | LightGBM | 3 | 863.59 | 962.77 | 3.56% | 0.515 |

A single scrape day would confound lead time with departure date completely. The available scrape dates give a limited, observational lead-time signal. Airline and baggage allowance are intertwined. The model estimates listed fares. Domestic airline names are used as a proxy for direct service. The model cannot see demand, seats left or connecting itineraries, and foreign carriers are excluded.

[Feature importance on the holdout](fare_importance.png)
