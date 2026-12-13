# Three-minute live demo

All numbers are from [NUMBERS.md](NUMBERS.md). Revenue, seat factor and pace are **Simulated**.

## Before you start

1. Run `scripts\start_demo.bat`. It empties the demo database and checks that flights A, B and C reproduce. If they don't, it refuses to start. It then opens the API (8010) and the dashboard (8502). Decisions go to `data\demo\`, never to the real audit log.
2. Open http://127.0.0.1:8502. Open **Model & Data** once so the behaviour grid is cached, because the first load takes about 6 s.
3. In the sidebar, check that the caption "Demo database in use" is shown. Keep the scenario at **Baseline (default spread)**.
4. Do not use **Update actual load** on flights A, B or C. A manual reading replaces the Simulated estimate and changes the advice. If it happens, run `scripts\reset_demo.bat`.

## Run of show

| Time | Click | Say (one point) |
| --- | --- | --- |
| 0:00 to 0:20 | **Overview** tab. Point to the KPI tiles and the **Demand is simulated** badge. Click the badge, which jumps to the assumptions list, then return to Overview. | "We see PIA against public rival fares. Everything about demand is simulated and labelled." |
| 0:20 to 0:40 | Set **Departure date** to **2027/01/10**. Open **Market Fares**. Turn on **Client flights only**. Set **Baggage** to **No checked baggage**. | "These are public Sastaticket listings, with PIA rows shaded." |
| 0:40 to 1:00 | Select the **PK-369 16:30** row (flight A). | "Selecting a PIA fare opens its recommendation." |
| 1:00 to 1:30 | The **Recommendations** view opens on flight A. Point to the seat factor (4.7% against 15.2% expected, **behind**), the price index (1.081) and the reason. | "Bookings are behind pace and we are above the rival median, so the rule cuts 4.00%, to PKR 28,556." |
| 1:30 to 1:50 | Enter analyst name **Demo**. On flight A click **Apply recommendation** (Accept). | "The analyst stays in control. Nothing is published automatically." |
| 1:50 to 2:10 | Select flight B (**PK-301 10:00**, ahead of pace, +10.62% to PKR 27,364). Click **Override price**. Enter **50000** in **Final price (PKR)** and show the red message "Enter a price from PKR 20,942 to PKR 44,875" (Save is disabled). Then enter **27000** and click **Save override**. | "An edit must stay inside the guardrails of 0.7 to 1.5 times the expected fare." |
| 2:10 to 2:25 | Select flight C (**PK-309 19:00**, on pace, hold). Click **Decline**, set **Decline reason** to **Strategic fare**, then click **Confirm decline**. | "Rejections need a reason, so the audit log shows why." |
| 2:25 to 2:35 | Open **Decision history**. Show the three decisions. Click **Export decision history CSV**. | "Every decision is stored with analyst, time and price, and can be exported." |
| 2:35 to 2:50 | **Simulation** tab. Show the booking curve, the policy table and the behaviour table. | "In the simulator seat factor leads at the configured demand, but the ranking changes at lower demand. We report that." |
| 2:50 to 3:00 | **Model & Data** tab. Show the fare-model comparison and the assumptions list. | "LightGBM lost to a median baseline (MAE 3,441 against 2,686 PKR), so we serve the median." |

## Unsuccessful cases (for the video)

Run `.venv\Scripts\python.exe scripts\demo_terminal.py` in a terminal while the demo is running. It prints three results:
- a **success**, POST /recommend for flight A at −4.00%;
- a **blocked edit**, an HTTP 422 saying "Final price must be between PKR 20,942 and PKR 44,875";
- **no data**, an HTTP 404 saying "No listed fares for ISB to KHI on 2027-03-01".

The same guardrail failure appears in the dashboard when you override with 50000 (step 1:50 above). A date outside the data shows an empty-state message.

## After the recording

Run `scripts\reset_demo.bat` before every new take.
