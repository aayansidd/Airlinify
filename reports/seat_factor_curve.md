# Phase 6.5 simulator verification

25 held-out PIA flights and 1,000 matched Simulated scenarios per setting. This diagnostic starts with empty cabins under both profiles to isolate the effect of pricing and demand. The separate policy test starts with seats already booked at the snapshot.

Phase 6 chose 1.05× on its independent tuning flights. At that multiplier the old default held-out test sold out in 87.3% of runs. The extra 5% collected more per ticket while barely reducing sales. The old full held-out grid peaked at 1.35×, and its less sensitive case still peaked at the 1.50× grid boundary. Aircraft capacity and price guardrails masked how demand responded over much of that grid.

The revised assumption reduces starting purchase odds at the rival median from 50% to about 35% and increases price sensitivity from 3 to 4. The change targets less saturation and a clearer price response, without selecting a policy. It is a hypothetical shape check, with no DCS calibration.

## Original demand

Each cell gives mean Simulated revenue (PKR) and Simulated sellout share.

| Multiplier | Default | Sensitivity −30% | Sensitivity +30% | Clipped by guardrails |
| ---: | ---: | ---: | ---: | ---: |
| 0.70× | 3,480,761 / 100.0% | 3,480,761 / 100.0% | 3,480,761 / 100.0% | 55.8% |
| 0.75× | 3,626,817 / 100.0% | 3,626,817 / 100.0% | 3,626,817 / 100.0% | 21.1% |
| 0.80× | 3,834,782 / 100.0% | 3,834,782 / 100.0% | 3,834,782 / 100.0% | 12.9% |
| 0.85× | 4,061,757 / 99.9% | 4,061,793 / 100.0% | 4,061,227 / 99.7% | 4.7% |
| 0.90× | 4,292,469 / 99.6% | 4,293,591 / 99.9% | 4,287,418 / 97.9% | 0.0% |
| 0.95× | 4,523,978 / 97.6% | 4,531,045 / 99.7% | 4,487,131 / 91.3% | 0.0% |
| 1.00× | 4,730,141 / 92.2% | 4,766,402 / 98.7% | 4,629,892 / 86.9% | 0.0% |
| 1.05× | 4,895,011 / 87.3% | 4,994,222 / 96.2% | 4,753,542 / 85.6% | 0.0% |
| 1.10× | 5,040,574 / 85.8% | 5,205,340 / 92.1% | 4,863,694 / 82.7% | 0.0% |
| 1.15× | 5,179,898 / 82.2% | 5,395,092 / 88.8% | 4,953,900 / 76.3% | 9.6% |
| 1.20× | 5,327,368 / 76.8% | 5,584,721 / 87.4% | 5,051,772 / 72.7% | 14.3% |
| 1.25× | 5,459,334 / 73.4% | 5,766,244 / 83.8% | 5,114,961 / 61.1% | 14.3% |
| 1.30× | 5,563,647 / 67.0% | 5,931,920 / 79.7% | 5,053,926 / 42.8% | 14.3% |
| 1.35× | 5,603,576 / 53.0% | 6,078,898 / 75.6% | 4,869,856 / 26.9% | 14.3% |
| 1.40× | 5,551,899 / 38.4% | 6,208,560 / 72.0% | 4,602,997 / 17.2% | 14.3% |
| 1.45× | 5,447,936 / 25.3% | 6,319,915 / 66.3% | 4,335,383 / 11.4% | 35.8% |
| 1.50× | 5,353,649 / 17.0% | 6,402,945 / 60.4% | 4,117,337 / 9.1% | 44.2% |

- Configured sensitivity. Revenue peaks at 1.35× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor falls below 50% by 1.70×.
- Sensitivity -30%. Revenue peaks at 1.50× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor falls below 50% by 2.00×.
- Sensitivity +30%. Revenue peaks at 1.25× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor falls below 50% by 1.60×.

## Revised demand

Each cell gives mean Simulated revenue (PKR) and Simulated sellout share.

| Multiplier | Default | Sensitivity −30% | Sensitivity +30% | Clipped by guardrails |
| ---: | ---: | ---: | ---: | ---: |
| 0.70× | 3,480,761 / 100.0% | 3,480,703 / 99.9% | 3,480,761 / 100.0% | 55.8% |
| 0.75× | 3,625,788 / 99.6% | 3,625,756 / 99.6% | 3,625,788 / 99.7% | 21.1% |
| 0.80× | 3,822,857 / 96.2% | 3,827,744 / 97.6% | 3,815,156 / 94.7% | 12.9% |
| 0.85× | 3,993,893 / 88.6% | 4,030,692 / 92.4% | 3,948,928 / 87.1% | 4.7% |
| 0.90× | 4,127,843 / 86.1% | 4,204,772 / 87.5% | 4,052,700 / 85.7% | 0.0% |
| 0.95× | 4,256,090 / 85.2% | 4,368,096 / 85.2% | 4,156,149 / 85.1% | 0.0% |
| 1.00× | 4,363,024 / 79.5% | 4,510,181 / 81.2% | 4,233,703 / 77.2% | 0.0% |
| 1.05× | 4,428,475 / 73.2% | 4,626,673 / 75.1% | 4,259,017 / 71.5% | 0.0% |
| 1.10× | 4,453,257 / 63.8% | 4,714,624 / 69.6% | 4,206,400 / 54.4% | 0.0% |
| 1.15× | 4,391,753 / 43.5% | 4,778,199 / 60.4% | 3,991,367 / 31.3% | 9.6% |
| 1.20× | 4,225,782 / 27.1% | 4,810,151 / 46.1% | 3,667,062 / 17.1% | 14.3% |
| 1.25× | 3,984,736 / 15.3% | 4,762,784 / 31.4% | 3,285,903 / 10.6% | 14.3% |
| 1.30× | 3,686,694 / 9.9% | 4,643,362 / 19.2% | 2,902,260 / 7.4% | 14.3% |
| 1.35× | 3,376,203 / 7.0% | 4,473,069 / 11.7% | 2,533,861 / 5.0% | 14.3% |
| 1.40× | 3,066,892 / 5.1% | 4,267,030 / 8.9% | 2,197,170 / 3.9% | 14.3% |
| 1.45× | 2,802,602 / 3.6% | 4,081,163 / 6.8% | 1,906,571 / 0.9% | 35.8% |
| 1.50× | 2,587,429 / 0.9% | 3,931,932 / 4.7% | 1,676,581 / 0.0% | 44.2% |

- Configured sensitivity. Revenue peaks at 1.10× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor falls below 50% by 1.40×.
- Sensitivity -30%. Revenue peaks at 1.20× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor falls below 50% by 1.60×.
- Sensitivity +30%. Revenue peaks at 1.05× in the guardrailed grid. Before guardrail clipping, mean Simulated departure seat factor falls below 50% by 1.30×.

[Simulated price-response plots](seat_factor_curve.png)
