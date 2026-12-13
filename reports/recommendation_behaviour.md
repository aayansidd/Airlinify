# Recommendation behaviour

Observed market context PIA 2026-12-27_19:00:00_PK-309 on ISB-KHI. Median PKR 33,082. Limits PKR 20,942 to 44,875. Below and above market start at 90% and 110% of the median, rounded to PKR.

Behind pace and above market usually triggers a decrease. Ahead of pace and at or below market can support an increase. Very full flights close to departure move toward their ceiling, and very empty flights get a cut within their floor. The grid tests pricing logic with hypothetical inputs. Accuracy on real flights requires validation with actual bookings.

| Days out | Input Simulated seat factor | Below market | At market | Above market |
| --- | --- | --- | --- | --- |
| 3 | 0% | Decrease -12.0% | Decrease -12.0% | Decrease -12.0% |
| 3 | 20% | Decrease -12.0% | Decrease -12.0% | Decrease -12.0% |
| 3 | 40% | Decrease -12.0% | Decrease -12.0% | Decrease -12.0% |
| 3 | 60% | Decrease -2.0% | Decrease -2.0% | Decrease -6.3% |
| 3 | 80% | Hold +0.0% | Hold +0.0% | Hold +0.0% |
| 3 | 95% | Increase +17.8% | Increase +12.5% | Increase +8.2% |
| 3 | 100% | Increase +17.8% | Increase +12.5% | Increase +8.2% |
| 7 | 0% | Decrease -12.0% | Decrease -12.0% | Decrease -12.0% |
| 7 | 20% | Decrease -12.0% | Decrease -12.0% | Decrease -12.0% |
| 7 | 40% | Decrease -12.0% | Decrease -12.0% | Decrease -12.0% |
| 7 | 60% | Hold +0.0% | Hold +0.0% | Hold +0.0% |
| 7 | 80% | Increase +5.6% | Increase +5.6% | Hold +0.0% |
| 7 | 95% | Increase +17.8% | Increase +12.5% | Increase +8.2% |
| 7 | 100% | Increase +17.8% | Increase +12.5% | Increase +8.2% |
| 14 | 0% | Hold +0.0% | Hold +0.0% | Decrease -12.0% |
| 14 | 20% | Hold +0.0% | Hold +0.0% | Decrease -8.8% |
| 14 | 40% | Hold +0.0% | Hold +0.0% | Hold +0.0% |
| 14 | 60% | Increase +5.2% | Increase +5.2% | Hold +0.0% |
| 14 | 80% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
| 14 | 95% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
| 14 | 100% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
| 30 | 0% | Hold +0.0% | Hold +0.0% | Decrease -4.2% |
| 30 | 20% | Increase +4.0% | Increase +4.0% | Hold +0.0% |
| 30 | 40% | Increase +9.8% | Increase +9.8% | Hold +0.0% |
| 30 | 60% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
| 30 | 80% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
| 30 | 95% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
| 30 | 100% | Increase +12.0% | Increase +12.0% | Hold +0.0% |
