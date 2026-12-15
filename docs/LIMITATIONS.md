# Limitations

Every number here is from [NUMBERS.md](NUMBERS.md).

1. **Demand and revenue are simulated.**
   - The workbooks contain public fare listings only.
   - Every seat-factor, pace, booking, load and revenue figure comes from a seeded simulator whose parameters are hand-set assumptions (marked `ASSUMPTION` in `config/config.yaml`).
   - The results show how the rules behave under those assumptions. They are not real-world revenue.
2. **No real load data.** The `DCS LOAD` column holds only `-`, `Skipped` or `N/A`. No booking curve, arrival rate or price sensitivity has been calibrated.
3. **The policy ranking depends on the assumed demand level.**
   - At the configured level nearly every flight sells out (mean load about 100%), so the policy that charges the most wins.
   - At half the arrival rate, match lowest wins and seat factor ranks third.
   - At a quarter of the rate, keep current wins and seat factor ranks sixth.
   - A flat 1.25x price chosen in hindsight ties seat factor (−13,286 PKR, 95% interval −31,987 to 5,414).
   - In the stress-test scenario, time-based beats seat factor.
   - Only real load data can choose the right level.
4. **The evaluation is partly circular.** The served rule reacts to a seat factor that, without real loads, is produced by the same simulator that scores it.
5. **LightGBM lost to the median baseline.** Holdout MAE was 3,441 PKR against 2,686 PKR, so the median is served.
   - The holdout is small: 1,749 fares, 108 flights, 2 scrape days and 8 departure days.
   - The served model was chosen on that same holdout, so its MAE is slightly optimistic.
   - The client airline (PIA) is the hardest to predict.
6. **Q-learning trained only on short lead times.**
   - Training flights had at most 11 days left at their first quote (median 0.9). Held-out flights had 22.7 to 30.1.
   - So 88.9% of held-out decisions fall in states the table never learned, and the greedy policy holds 95.1% of the time.
   - It ties the random control and is not served.
7. **Narrow data.**
   - One route (ISB to KHI), 20 scrape days, 987 flights and one client airline (PIA).
   - The days-to-departure effect is observational and confounded with departure and scrape dates.
   - Airline and baggage allowance are intertwined.
8. **Foreign and connecting itineraries are excluded.** The workbooks have no stop counts, so the domestic carrier list stands in for "direct". Foreign carriers are not modelled.
9. **Prices are listings, not sales, and are barely verified.** The scraped prices have been checked against the workbooks only. Scraped prices have not been verified against the live site; a 20-row check sheet is provided in reports/spot_check_sheet.csv. Treat price accuracy as unverified. See [SPOT_CHECK.md](SPOT_CHECK.md).
10. **The fare model cannot use seat factor yet.** The optional `real_seat_factor` feature stays off until 200 distinct real load snapshots exist (`min_real_load_snapshots`). Today there are none in the committed data.
11. **The rule is hand-tuned and advisory.** Thresholds and steps are not learned. Recommendations are never published automatically, and an analyst must accept, edit or reject each one.
