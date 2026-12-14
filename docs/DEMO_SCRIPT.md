# Three-minute live demo

All numbers are from [NUMBERS.md](NUMBERS.md). Revenue, seat factor and pace are **Simulated**. Every name below is the exact text on the screen, and each step says which tab it is in. Screenshots of each tab are in [screenshots](screenshots/).

## Before you start

1. Run `scripts\start_demo.bat`. It empties the demo database and checks that flights A, B and C reproduce. If they don't, it refuses to start. It then opens the API (8010) and the dashboard (8502). Decisions go to `data\demo\`, never to the real audit log.
2. Open http://127.0.0.1:8502. Open the **Simulation** tab once so the **Recommendation behaviour** grid is cached, because the first load takes about 6 s. Then return to **Overview**.
3. In the sidebar (the `>>` arrow at the top left), check that the caption "Demo database in use" is shown. Keep **Simulation scenario** at **Baseline (default spread)**.
4. Do not use **Update actual load** on flights A, B or C. A manual reading replaces the Simulated estimate and changes the advice. If it happens, run `scripts\reset_demo.bat`.

## Run of show

The tabs are **Overview**, **Market Fares**, **Recommendations**, **Simulation** and **Model & Data**. The **Route** and **Departure date** fields above the tabs apply to all of them.

| Time | Where | Click | Say (one point) |
| --- | --- | --- | --- |
| 0:00 to 0:20 | **Overview** tab | In **Departure date**, click the date and type `20270110` (shows 2027 / 01 / 10), then click an empty part of the page. Point to the **Market position** tiles and the green **Demand is simulated** button at the top right. Click that button. It opens the **Model & Data** tab at **Simulated demand assumptions**. Click the **Overview** tab to return. | "We see PIA against public rival fares. Everything about demand is simulated and labelled." |
| 0:20 to 0:40 | **Market Fares** tab | Open the **Market Fares** tab. In the **Market fare filters and listings** panel, turn on **Client flights only**. Set **Baggage** to **No checked baggage**. The line under the filters reads "3 of 45 listed fare options". | "These are public Sastaticket listings, with PIA rows shaded." |
| 0:40 to 1:00 | **Market Fares** tab | In the table, tick the checkbox at the left of the **PK-369**, 16:30 row (flight A). The dashboard switches to the **Recommendations** tab. | "Selecting a PIA fare opens its recommendation." |
| 1:00 to 1:30 | **Recommendations** tab | The panel on the right is titled **PK-369 · No checked baggage**. Point to the badge "Simulated · Baseline (default spread) · 5% seat factor · Behind", the line "PKR 29,746 → PKR 28,556 (-4.0%)" and the reason ending "Reduce the fare." | "Bookings are behind pace and we are above the rival median, so the rule cuts 4.00%, to PKR 28,556." |
| 1:30 to 1:50 | **Recommendations** tab | In **Analyst name** (in the **Advisory recommendations** card at the top) type `Demo` and press Tab. In the panel on the right click **Apply recommendation**. The message "Saved accepted for PK-369." appears. | "The analyst stays in control. Nothing is published automatically." |
| 1:50 to 2:10 | **Recommendations** tab | In the table, tick the **PK-301**, 10:00, **No checked baggage** row (flight B, ahead of pace, +10.62% to PKR 27,364). Click **Override price**. Enter `50000` in **Final price (PKR)** and press Tab. The red message "Enter a price from PKR 20,942 to PKR 44,875." appears and **Save override** is disabled. Enter `27000`, press Tab, then click **Save override**. | "An edit must stay inside the guardrails of 0.7 to 1.5 times the expected fare." |
| 2:10 to 2:25 | **Recommendations** tab | Tick the **PK-309**, 19:00, **No checked baggage** row (flight C, on pace, hold). Click **Decline**. Set **Decline reason** to **Strategic fare**, then click **Confirm decline**. | "Declines need a reason, so the audit log shows why." |
| 2:25 to 2:35 | **Recommendations** tab | Scroll to the **Decision history** section at the bottom of the same tab. (From **Overview**, the **Decision history** button goes straight to it.) Show the three records. Click **Export decision history CSV**, then **Export as Excel (.xlsx)**. | "Every decision is stored with analyst, time and price, and can be exported." |
| 2:35 to 2:50 | **Simulation** tab | Open the **Simulation** tab. Under **Flight and baggage for simulation** pick **PK-369 · 16:30 · No checked baggage**. Scroll through the three sections: **Booking curve**, **Policy comparison (Simulated)** and **Recommendation behaviour**. In **Recommendation behaviour**, choose **7 days** under **Days to departure in behaviour grid**. | "In the simulator seat factor leads at the configured demand, but the ranking changes at lower demand. We report that." |
| 2:50 to 3:00 | **Model & Data** tab | Open the **Model & Data** tab. Show **Fare prediction accuracy**, then open **Accuracy by model and airline**. Scroll to **Simulated demand assumptions**. | "LightGBM lost to a median baseline (MAE 3,441 against 2,686 PKR), so we serve the median." |

### Where things are

| Name on screen | Tab | Section |
| --- | --- | --- |
| **Client flights only**, **Baggage**, **Market fare filters and listings** | **Market Fares** | **Market fares** |
| **Analyst name**, **Accept all pending**, review table, **Export recommendations CSV** | **Recommendations** | **Advisory recommendations** |
| **Apply recommendation**, **Override price**, **Decline**, **Undo decision** | **Recommendations** | Panel on the right, titled with the flight and baggage |
| **Show decisions**, **Export decision history CSV**, **Export as Excel (.xlsx)** | **Recommendations** | **Decision history** (bottom of the tab) |
| **Flight and baggage for simulation** | **Simulation** | **Simulated revenue comparison** |
| Booking curve chart | **Simulation** | **Booking curve** (it needs the flight chosen above; the tab says which one it shows) |
| Policy table, **Simulated price sensitivity** | **Simulation** | **Policy comparison (Simulated)** |
| Behaviour grid, **Days to departure in behaviour grid** | **Simulation** | **Recommendation behaviour** |
| **Simulated demand assumptions** | **Model & Data** | Bottom of the tab. The **Demand is simulated** button jumps here. |

## Unsuccessful cases (for the video)

Run `.venv\Scripts\python.exe scripts\demo_terminal.py` in a terminal while the demo is running. It prints three results:
- a **success**, POST /recommend for flight A at -4.00%;
- a **blocked edit**, an HTTP 422 saying "Final price must be between PKR 20,942 and PKR 44,875";
- **no data**, an HTTP 404 saying "No listed fares for ISB to KHI on 2027-03-01".

The same guardrail failure appears in the dashboard when you override with 50000 (the 1:50 step above). A date outside the data shows an empty-state message.

## Exports

- **Export decision history CSV** and **Export as Excel (.xlsx)** save every row shown in **Decision history**. The columns are Decision ID, Decided at (PKT), Analyst, Route, Flight, Departure (PKT), Fare class, Decision, Current price (PKR), Recommended price (PKR), Final price (PKR), Change vs current (%), Reason, Note, Replaces decision ID and Status. A dash means there is no data for that cell, for example the final price of a declined decision.
- The file names carry the date, for example `airlinify-decision-history-pia-2026-12-14.csv`.

## After the recording

Run `scripts\reset_demo.bat` before every new take.
